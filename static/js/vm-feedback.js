/* Feedback form. When the server has a GitHub token (VERMICELLI_FEEDBACK_TOKEN) the form files the
   issue itself and shows its link; otherwise it opens a prefilled issue on GitHub in a new tab, where
   the person reviews it and presses Submit. */
(function () {
    'use strict';

    const REPO = 'https://github.com/namig7/vermicelli';
    const KINDS = [
        { key: 'bug', label: 'Something is broken', hint: 'An error, wrong data or a page that does not work.', title: 'Bug: ', labels: 'bug' },
        { key: 'idea', label: 'An idea or request', hint: 'Something that would make Vermicelli better.', title: 'Idea: ', labels: 'enhancement' },
        { key: 'question', label: 'A question', hint: 'How something works or how to set it up.', title: 'Question: ', labels: 'question' }
    ];
    let directAvailable = null;

    function checkDirect() {
        if (directAvailable !== null) return Promise.resolve(directAvailable);
        return fetch('/api/feedback', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
            .then(function (response) { return response.ok ? response.json() : { direct: false }; })
            .then(function (data) { directAvailable = !!data.direct; return directAvailable; })
            .catch(function () { return false; });
    }

    function formHtml(direct) {
        return `
            <p class="vm-feedback-intro">${direct
                ? 'Your feedback becomes an issue on the project\'s GitHub page. Everyone can read it there, so leave out passwords and private data.'
                : 'Feedback goes to the project\'s GitHub page. Nothing is sent until you press Submit there.'}</p>
            <fieldset class="vm-feedback-kinds">
                <legend class="vm-label">What is it about?</legend>
                ${KINDS.map(function (kind, index) {
                    return `<label class="vm-feedback-kind">
                        <input type="radio" name="vmFeedbackKind" value="${kind.key}"${index === 0 ? ' checked' : ''}>
                        <span class="vm-feedback-kind-text"><b>${kind.label}</b><small>${kind.hint}</small></span>
                    </label>`;
                }).join('')}
            </fieldset>
            <div class="vm-field">
                <label class="vm-label" for="vmFeedbackTitle">Short summary</label>
                <input id="vmFeedbackTitle" class="vm-input" maxlength="120" autocomplete="off">
            </div>
            <div class="vm-field">
                <label class="vm-label" for="vmFeedbackText">Details <span class="vm-optional">(optional)</span></label>
                <textarea id="vmFeedbackText" class="vm-input vm-feedback-text" rows="5" maxlength="6000" placeholder="What happened, what you expected, steps to reproduce…"></textarea>
            </div>
            <label class="vm-feedback-context"><input type="checkbox" id="vmFeedbackContext" checked><span>Add the page and browser to the issue</span></label>
            <p class="vm-feedback-alt">Prefer to look first? <a href="${REPO}/issues" target="_blank" rel="noopener noreferrer">Open issues</a> · <a href="${REPO}" target="_blank" rel="noopener noreferrer">GitHub repository</a></p>`;
    }

    function collect(content) {
        const key = (content.querySelector('input[name="vmFeedbackKind"]:checked') || {}).value || 'bug';
        const kind = KINDS.find(function (item) { return item.key === key; }) || KINDS[0];
        let details = content.querySelector('#vmFeedbackText').value.trim();
        if (content.querySelector('#vmFeedbackContext').checked) {
            details += `\n\n---\nPage: ${location.pathname}\nBrowser: ${navigator.userAgent}`;
        }
        return { kind: kind, summary: content.querySelector('#vmFeedbackTitle').value.trim(), details: details.trim() };
    }

    /* `existing` is the form from an earlier attempt whose sending failed, so nothing typed is lost. */
    function feedback(existing) {
        checkDirect().then(function (direct) {
            let content = existing;
            if (!content) {
                content = document.createElement('div');
                content.className = 'vm-feedback';
                content.innerHTML = formHtml(direct);
            }
            window.VM.dialog({
                title: 'Send feedback',
                content: content,
                className: 'vm-feedback-modal',
                wide: true,
                confirmButtonText: direct ? 'Send' : 'Continue on GitHub',
                showCancelButton: true,
                initialFocus: '#vmFeedbackTitle',
                preConfirm: function () {
                    const title = content.querySelector('#vmFeedbackTitle');
                    if (!title.value.trim()) {
                        title.setAttribute('aria-invalid', 'true');
                        title.focus();
                        return false;
                    }
                    return true;
                }
            }).then(function (result) {
                if (!result.isConfirmed) return;
                const data = collect(content);
                if (!direct) {
                    const url = `${REPO}/issues/new?labels=${encodeURIComponent(data.kind.labels)}&title=${encodeURIComponent(data.kind.title + data.summary)}&body=${encodeURIComponent(data.details)}`;
                    window.open(url, '_blank', 'noopener');
                    return;
                }
                fetch('/api/feedback', {
                    method: 'POST',
                    credentials: 'same-origin',
                    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
                    body: JSON.stringify({ kind: data.kind.key, summary: data.summary, details: data.details })
                }).then(function (response) {
                    return response.json().then(function (body) { return { ok: response.ok, body: body }; });
                }).then(function (reply) {
                    if (!reply.ok) throw new Error(reply.body && reply.body.error ? reply.body.error : 'Could not send the feedback.');
                    window.VM.dialog({
                        title: 'Thank you',
                        icon: 'success',
                        text: 'Your feedback is now an issue on GitHub. You can follow it there.',
                        confirmButtonText: 'Open the issue',
                        showCancelButton: true,
                        cancelButtonText: 'Close'
                    }).then(function (next) { if (next.isConfirmed && reply.body.url) window.open(reply.body.url, '_blank', 'noopener'); });
                }).catch(function (error) {
                    if (window.VM.toast) window.VM.toast({ type: 'error', title: 'Feedback not sent', text: error.message });
                    feedback(content);
                });
            });
        });
    }

    window.VM = Object.assign(window.VM || {}, { feedback: feedback, repositoryUrl: REPO });
}());
