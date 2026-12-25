"""Read branches, commits and builds from GitHub, GitLab, Bitbucket and Gitea/Forgejo.

An access token belongs to one server. It is sent only to the address configured for it
(GITHUB_URL, GITLAB_URL, GITEA_URL), never to a host that merely appears in a repository link.
"""
import json
import os
import threading
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

REQUEST_TIMEOUT = 15     # the list of branches; without it there is nothing to show
DETAIL_TIMEOUT = 6
DETAIL_WORKERS = 4
MAX_REQUESTS = 40        # per repository and sync; what is left over is read by the next sync
MAX_SECONDS = 10         # for the details of the branches
MAX_BRANCH_PAGES = 3
BUILD_SETTLED_AFTER = timedelta(days=7)

PROVIDER_NAMES = {'github': 'GitHub', 'gitlab': 'GitLab', 'bitbucket': 'Bitbucket', 'gitea': 'Gitea'}
PUBLIC_SERVERS = {'github': 'https://github.com', 'gitlab': 'https://gitlab.com', 'bitbucket': 'https://bitbucket.org'}

# web: address of the server; api: base of its API; path: owner/repository; token: '' when none applies.
Repository = namedtuple('Repository', 'provider web api path token')


class RepositoryError(ValueError):
    """The repository could not be read; the message is meant for people."""


class RateLimited(RepositoryError):
    pass


# --- Which server a link belongs to -----------------------------------------------------------
def _origin(url):
    parsed = urlparse(url)
    return parsed.scheme, (parsed.hostname or '').lower(), parsed.port or {'http': 80, 'https': 443}.get(parsed.scheme)


def _same_server(link, server):
    """Host and port match; http and https on their default ports count as the same server."""
    left, right = urlparse(link), urlparse(server)
    if (left.hostname or '').lower().removeprefix('www.') != (right.hostname or '').lower().removeprefix('www.'):
        return False
    return _origin(link)[2] == _origin(server)[2] or (left.port is None and right.port is None)


def _api_base(provider, web):
    if web == PUBLIC_SERVERS['github']:
        return 'https://api.github.com'
    if web == PUBLIC_SERVERS['bitbucket']:
        return 'https://api.bitbucket.org/2.0'
    return web + {'github': '/api/v3', 'gitlab': '/api/v4', 'gitea': '/api/v1'}[provider]


def configured_servers():
    """[(provider, address, token)]: the configured servers first, then the public ones."""
    servers = []
    for provider in ('github', 'gitlab', 'gitea', 'bitbucket'):
        address = (os.environ.get(f'{provider.upper()}_URL') or '').strip().rstrip('/') if provider != 'bitbucket' else ''
        address = address or PUBLIC_SERVERS.get(provider, '')
        if address.startswith(('http://', 'https://')):
            servers.append((provider, address, (os.environ.get(f'{provider.upper()}_TOKEN') or '').strip()))
    known = {address for _, address, _ in servers}
    servers += [(provider, address, '') for provider, address in PUBLIC_SERVERS.items() if address not in known]
    return servers


def _repository_path(provider, path):
    path = unquote(path or '').strip('/')
    if provider == 'gitlab':
        path = path.split('/-/')[0]          # groups can be nested, so only the page part is cut
    else:
        path = '/'.join(path.split('/')[:2])
    path = path.removesuffix('.git')
    parts = path.split('/')
    return path if len(parts) >= 2 and all(part not in ('', '.', '..') for part in parts) else ''


def repository_candidates(link):
    """The servers this link may point to. One entry, unless the host is unknown and has to be tried."""
    link = (link or '').strip()
    try:
        parsed = urlparse(link)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname:
            return []
        for provider, web, token in configured_servers():
            prefix = urlparse(web).path.rstrip('/')
            if _same_server(link, web) and (parsed.path + '/').startswith(prefix + '/'):
                path = _repository_path(provider, parsed.path[len(prefix):])
                return [Repository(provider, web, _api_base(provider, web), path, token)] if path else []
        host = parsed.hostname.lower()
        web = f'{parsed.scheme}://{host}' + (f':{parsed.port}' if parsed.port else '')
    except ValueError:                        # e.g. a port that is not a number
        return []
    guesses = ('gitlab',) if 'gitlab' in host else ('gitea', 'gitlab')
    found = []
    for provider in guesses:                  # an unknown server never gets a token
        path = _repository_path(provider, parsed.path)
        if path:
            found.append(Repository(provider, web, _api_base(provider, web), path, ''))
    return found


def link_provider(link):
    """Provider of a link without asking the server: configured address first, then the host name."""
    candidates = repository_candidates(link)
    if len(candidates) == 1:
        return candidates[0].provider
    return 'bitbucket' if 'bitbucket' in (urlparse(link or '').netloc or '').lower() else 'gitea'


# --- Requests -----------------------------------------------------------------------------------
class _TokenSafeRedirects(HTTPRedirectHandler):
    """urllib repeats every header after a redirect; the token must not follow to another server."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        request = super().redirect_request(req, fp, code, msg, headers, newurl)
        if request is not None and _origin(req.full_url) != _origin(newurl):
            for name in ('Authorization', 'Private-token'):
                request.remove_header(name)
        return request


_opener = build_opener(_TokenSafeRedirects)


def request_headers(repository):
    headers = {'Accept': 'application/json', 'User-Agent': 'Vermicelli repository metadata sync'}
    if repository.token:
        if repository.provider == 'gitlab':
            headers['PRIVATE-TOKEN'] = repository.token
        elif repository.provider == 'gitea':
            headers['Authorization'] = f'token {repository.token}'
        else:
            headers['Authorization'] = f'Bearer {repository.token}'
    return headers


class Client:
    """Requests for one repository, limited in number and time."""

    def __init__(self, repository):
        self.repository = repository
        self.requests_left = MAX_REQUESTS
        self.deadline = None                  # set when the details begin
        self.lock = threading.Lock()

    def get(self, path, timeout=REQUEST_TIMEOUT):
        with self.lock:
            self.requests_left -= 1
        return self._request(path, timeout)

    def _request(self, path, timeout):
        request = Request(self.repository.api + path, headers=request_headers(self.repository))
        try:
            with _opener.open(request, timeout=timeout) as response:
                return json.loads(response.read().decode('utf-8'))
        except HTTPError as error:
            if error.code == 429 or (error.code == 403 and error.headers.get('X-RateLimit-Remaining') == '0'):
                self.requests_left = 0
                raise RateLimited(f'{PROVIDER_NAMES[self.repository.provider]} rate limit reached.') from error
            raise

    def try_get(self, path):
        """Like get, for details the sync can do without: None when refused, failed or out of budget."""
        with self.lock:
            left = DETAIL_TIMEOUT if self.deadline is None else self.deadline - time.monotonic()
            if self.requests_left <= 0 or left <= 0:
                return None
            self.requests_left -= 1
        try:
            return self._request(path, min(DETAIL_TIMEOUT, left))
        except (OSError, HTTPException, ValueError):
            return None

    def pages(self, path, size):
        """Items of a list, page by page (every provider here takes ?page=)."""
        items = []
        for page in range(1, MAX_BRANCH_PAGES + 1):
            batch = self.get(f'{path}&page={page}') if page == 1 else self.try_get(f'{path}&page={page}')
            batch = batch.get('values') if isinstance(batch, dict) else batch
            if not isinstance(batch, list):
                if page == 1:
                    raise RepositoryError('The server did not answer like a Git platform.')
                break
            items += batch
            if len(batch) < size:
                break
        return items


# --- Build status --------------------------------------------------------------------------------
BUILD_STATES = {
    'success': 'success', 'successful': 'success', 'neutral': 'success',
    'failure': 'failure', 'failed': 'failure', 'error': 'failure', 'timed_out': 'failure',
    'startup_failure': 'failure', 'action_required': 'pending',
    'pending': 'pending', 'running': 'pending', 'created': 'pending', 'preparing': 'pending', 'scheduled': 'pending',
    'waiting_for_resource': 'pending', 'waiting_for_callback': 'pending', 'manual': 'pending', 'inprogress': 'pending',
    'cancelled': 'cancelled', 'canceled': 'cancelled', 'canceling': 'cancelled', 'stopped': 'cancelled',
}


def build_state(value):
    """'none' means the server was asked and has no build; 'unknown' that there was no answer yet."""
    return BUILD_STATES.get(str(value or '').lower(), 'none')


def combined_state(states):
    """One status for a commit: a failure outweighs a running check, which outweighs the rest."""
    found = {build_state(state) for state in states}
    return next((state for state in ('failure', 'pending', 'cancelled', 'success') if state in found), 'none')


def _github_build(client, sha):
    """GitHub Actions reports check runs; other CI systems may still report commit statuses."""
    base = f'/repos/{quote(client.repository.path)}/commits/{sha}'
    newest = {}
    answered = False
    for page in range(1, 4):
        checks = client.try_get(f'{base}/check-runs?per_page=100&page={page}')
        if not isinstance(checks, dict):
            break
        answered = True
        runs = checks.get('check_runs') or []
        for run in runs:                      # a nightly job runs again on the same commit: the newest counts
            key = ((run.get('app') or {}).get('id'), run.get('name'))
            if key not in newest or (run.get('started_at') or '') > (newest[key].get('started_at') or ''):
                newest[key] = run
        if len(runs) < 100:
            break
    states = [run.get('conclusion') if run.get('status') == 'completed' else 'pending' for run in newest.values()]
    status = client.try_get(f'{base}/status')
    if isinstance(status, dict):
        answered = True
        if status.get('total_count'):         # without statuses GitHub answers "pending"
            states.append(status.get('state'))
    return combined_state(states) if answered else None


def _gitlab_build(client, sha):
    commit = client.try_get(f"/projects/{quote(client.repository.path, safe='')}/repository/commits/{sha}")
    if not isinstance(commit, dict):
        return None
    return build_state((commit.get('last_pipeline') or {}).get('status') or commit.get('status'))


def _bitbucket_build(client, sha):
    statuses = client.try_get(f'/repositories/{quote(client.repository.path)}/commit/{sha}/statuses?pagelen=100')
    if not isinstance(statuses, dict):
        return None
    return combined_state(item.get('state') for item in statuses.get('values') or [])


def _gitea_build(client, sha):
    status = client.try_get(f'/repos/{quote(client.repository.path)}/commits/{sha}/status')
    if not isinstance(status, dict):
        return None
    return build_state(status.get('state')) if status.get('total_count') else 'none'


BUILDS = {'github': _github_build, 'gitlab': _gitlab_build, 'bitbucket': _bitbucket_build, 'gitea': _gitea_build}


# --- Branches -------------------------------------------------------------------------------------
def parse_datetime(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc).replace(tzinfo=None) if parsed.tzinfo else parsed


def branch_url(repository, name):
    page = {'github': 'tree', 'gitlab': '-/tree', 'bitbucket': 'branch', 'gitea': 'src/branch'}[repository.provider]
    return f'{repository.web}/{quote(repository.path)}/{page}/{quote(name, safe="/")}'


def _branch(name, sha, note, when, default, protected=False):
    return {
        'branch_name': name,
        'commit_sha': sha or '',
        'commit_note': note or '',
        'last_commit_at': parse_datetime(when),
        'is_default': bool(default),
        'branch_status': 'default' if default else 'protected' if protected else 'active',
    }


def _list_github(client):
    base = f'/repos/{quote(client.repository.path)}'
    default = client.get(base).get('default_branch')
    branches = client.pages(f'{base}/branches?per_page=100', 100)
    if default and all(item.get('name') != default for item in branches):
        branches.append(client.try_get(f'{base}/branches/{quote(default, safe="")}') or {})
    return [_branch(item['name'], (item.get('commit') or {}).get('sha'), '', None, item['name'] == default, item.get('protected'))
            for item in branches if item.get('name')]


def _list_gitlab(client):
    base = f"/projects/{quote(client.repository.path, safe='')}"
    branches = client.pages(f'{base}/repository/branches?per_page=100', 100)
    if len(branches) >= 100 and not any(item.get('default') for item in branches):
        default = (client.try_get(base) or {}).get('default_branch')
        if default:
            branches.append(client.try_get(f'{base}/repository/branches/{quote(default, safe="")}') or {})
    result = []
    for item in branches:
        commit = item.get('commit') or {}
        if item.get('name'):
            result.append(_branch(item['name'], commit.get('id'), commit.get('message') or commit.get('title'),
                                  commit.get('committed_date') or commit.get('authored_date'), item.get('default'), item.get('protected')))
    return result


def _list_bitbucket(client):
    base = f'/repositories/{quote(client.repository.path)}'
    default = (client.get(base).get('mainbranch') or {}).get('name')
    branches = client.pages(f'{base}/refs/branches?pagelen=100', 100)
    if default and all(item.get('name') != default for item in branches):
        branches.append(client.try_get(f'{base}/refs/branches/{quote(default)}') or {})
    result = []
    for item in branches:
        target = item.get('target') or {}
        if item.get('name'):
            result.append(_branch(item['name'], target.get('hash'), target.get('message'), target.get('date'), item['name'] == default))
    return result


def _list_gitea(client):
    base = f'/repos/{quote(client.repository.path)}'
    default = client.get(base).get('default_branch')
    branches = client.pages(f'{base}/branches?limit=50', 50)
    if default and all(item.get('name') != default for item in branches):
        branches.append(client.try_get(f'{base}/branches/{quote(default)}') or {})
    result = []
    for item in branches:
        commit = item.get('commit') or {}
        if item.get('name'):
            result.append(_branch(item['name'], commit.get('id'), commit.get('message'), commit.get('timestamp'),
                                  item['name'] == default, item.get('protected')))
    return result


LISTS = {'github': _list_github, 'gitlab': _list_gitlab, 'bitbucket': _list_bitbucket, 'gitea': _list_gitea}


def _add_details(client, branch, known, now):
    """Commit text and build of one branch. What cannot change for a commit is not asked again."""
    same_commit = bool(known) and known.get('commit_sha') == branch['commit_sha']
    sha = quote(branch['commit_sha'], safe='')
    if branch['last_commit_at'] is None and sha:
        if same_commit and known.get('last_commit_at'):
            branch['commit_note'], branch['last_commit_at'] = known.get('commit_note') or '', known['last_commit_at']
        elif client.repository.provider == 'github':
            commit = (client.try_get(f'/repos/{quote(client.repository.path)}/commits/{sha}?per_page=1') or {}).get('commit') or {}
            when = (commit.get('committer') or {}).get('date') or (commit.get('author') or {}).get('date')
            branch['commit_note'], branch['last_commit_at'] = commit.get('message') or '', parse_datetime(when)
    known_build = (known.get('build_status') if same_commit else None) or 'unknown'
    old = bool(branch['last_commit_at'] and branch['last_commit_at'] < now - BUILD_SETTLED_AFTER)
    settled = same_commit and not branch['is_default'] and (
        known_build == 'success' or (old and known_build in ('failure', 'cancelled', 'none')))
    build = BUILDS[client.repository.provider](client, sha) if sha and not settled else None
    branch['build_status'] = build or known_build


def _problem(repository, error):
    """Why the repository could not be read, with the setting that would help."""
    if isinstance(error, RepositoryError):
        return error
    code = error.code if isinstance(error, HTTPError) else None
    name = PROVIDER_NAMES[repository.provider]
    if code in (401, 403, 404):
        variable = repository.provider.upper()
        if repository.token:
            return RepositoryError(f'{name} answered HTTP {code}. Check the link and that {variable}_TOKEN may read this repository.')
        if repository.web in PUBLIC_SERVERS.values():
            return RepositoryError(f'{name} answered HTTP {code}. Check the link. A private repository needs {variable}_TOKEN.')
        return RepositoryError(f'The server answered HTTP {code}. Check the link. '
                               'For a private repository or a server of your own, set its address and token (for example GITLAB_URL and GITLAB_TOKEN).')
    if code:
        return RepositoryError(f'{name} answered HTTP {code}.')
    return RepositoryError(f'{urlparse(repository.web).hostname} did not give a usable answer.')


def fetch_branches(link, known=None, now=None):
    """Branches of the linked repository, the default one first. `known` holds the branches stored by
    the previous sync, by name. Raises RepositoryError."""
    candidates = repository_candidates(link)
    if not candidates:
        raise RepositoryError('The link does not point to a repository.')
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    problem = None
    for repository in candidates:
        client = Client(repository)
        try:
            branches = LISTS[repository.provider](client)
        except (OSError, HTTPException, ValueError, AttributeError, TypeError) as error:
            problem = problem or _problem(repository, error)
            continue
        branches = list({branch['branch_name']: branch for branch in branches}.values())
        # Default branch first, then those never read: a large repository fills up over a few syncs.
        known = known or {}
        branches.sort(key=lambda item: (not item['is_default'], bool((known.get(item['branch_name']) or {}).get('last_commit_at'))))
        client.deadline = time.monotonic() + MAX_SECONDS
        with ThreadPoolExecutor(max_workers=DETAIL_WORKERS) as pool:
            list(pool.map(lambda branch: _add_details(client, branch, known.get(branch['branch_name']) or {}, now), branches))
        for branch in branches:
            branch.update(provider=repository.provider, branch_url=branch_url(repository, branch['branch_name']))
        return branches
    raise problem
