#!/bin/bash

# Default configuration values
DEFAULT_BASE_URL="http://localhost:8000"
DEFAULT_APP_ID=1
DEFAULT_RELEASE_NOTES="No release notes available."

# Parse arguments and flags
while [[ $# -gt 0 ]]; do
    case $1 in
        --appid)
            APP_ID="$2"
            shift 2
            ;;
        --version)
            VERSION_PART="$2"
            shift 2
            ;;
        --apikey|--api-key)
            API_KEY="$2"
            shift 2
            ;;
        --url)
            BASE_URL="$2"
            shift 2
            ;;
        --releasenotes)
            RELEASE_NOTES="$2"
            shift 2
            ;;
        --prerelease)
            PRERELEASE="$2"
            shift 2
            ;;
        --commit)
            COMMIT_SHA="$2"
            shift 2
            ;;
        --wait-verified)
            # Wait up to N seconds for a healthy deployment to report the new version; fail the job if none does.
            WAIT_VERIFIED="$2"
            shift 2
            ;;
        --require-commit)
            # Only count a deployment that also reports the released commit, not one that matches by version alone.
            REQUIRE_COMMIT=1
            shift
            ;;
        --environment)
            # With --wait-verified or --verify: only count deployments of this environment (e.g. production).
            VERIFY_ENVIRONMENT="$2"
            shift 2
            ;;
        --verify)
            # Do not create a version: only check (and with --wait-verified, wait for) an existing one.
            VERIFY_VERSION="$2"
            shift 2
            ;;
        --poll)
            POLL_SECONDS="$2"
            shift 2
            ;;
        *)
            echo "Error: Invalid argument '$1'"
            exit 1
            ;;
    esac
done

# Apply default values if flags are not provided
BASE_URL=${BASE_URL:-$DEFAULT_BASE_URL}
APP_ID=${APP_ID:-$DEFAULT_APP_ID}
API_KEY=${API_KEY:-${VERMICELLI_API_KEY:-}}
RELEASE_NOTES=${RELEASE_NOTES:-${CI_COMMIT_MESSAGE:-${GITHUB_EVENT_HEAD_COMMIT_MESSAGE:-${GITEA_COMMIT_MESSAGE:-$DEFAULT_RELEASE_NOTES}}}}
# The released commit, so Vermicelli can link to it: --commit, or the CI provider's variable.
COMMIT_SHA=${COMMIT_SHA:-${GITHUB_SHA:-${CI_COMMIT_SHA:-${GITEA_SHA:-${BITBUCKET_COMMIT:-}}}}}

# Ensure the required API key is provided
if [ -z "$API_KEY" ]; then
    echo "Error: Missing required flag --apikey. Usage: ./update.sh --apikey <api-key> --appid <id> [--releasenotes <notes>] [--commit <sha>] [--url <base-url>] [--wait-verified <seconds> [--environment <env>] [--require-commit]] | --verify <version>"
    exit 1
fi
if [ -n "$VERSION_PART" ]; then
    VERSION_PART=$(printf '%s' "$VERSION_PART" | tr '[:upper:]' '[:lower:]')
fi

# API endpoints
UPDATE_ENDPOINT="/app/$APP_ID/update_version"

# Function to update the version
update_version() {
    echo "Updating version for application ID $APP_ID..."
    PAYLOAD=$(jq -n \
        --arg releasenotes "$RELEASE_NOTES" \
        --arg version_part "${VERSION_PART:-}" \
        --arg prerelease "${PRERELEASE:-}" \
        --arg commit "${COMMIT_SHA:-}" \
        '{releasenotes: $releasenotes}
         + (if $version_part == "" then {} else {version_part: $version_part} end)
         + (if $prerelease == "" then {} else {prerelease: $prerelease} end)
         + (if $commit == "" then {} else {commit: $commit} end)')

    RESPONSE=$(curl -s -X POST -H "Content-Type: application/json" \
        -H "X-API-Key: $API_KEY" \
        -d "$PAYLOAD" \
        "$BASE_URL$UPDATE_ENDPOINT")
    
    echo "Response: $RESPONSE" >&2
    
    NEW_VERSION=$(echo "$RESPONSE" | jq -r '.new_version')
    
    if [ "$NEW_VERSION" == "null" ]; then
        echo "Error: Failed to update version. Response: $RESPONSE" >&2
        exit 1
    fi
    
    echo "Version updated successfully. New version: $NEW_VERSION"
}

# Ask Vermicelli whether a healthy deployment has reported a version yet.
# Exit 0 when verified, 1 when not (after waiting --wait-verified seconds, if given).
verify_version() {
    local version="$1"
    local wait_seconds="${WAIT_VERIFIED:-0}"
    local poll="${POLL_SECONDS:-15}"
    local deadline=$(( $(date +%s) + wait_seconds ))
    local query="version=$(jq -rn --arg v "$version" '$v|@uri')"
    if [ -n "$VERIFY_ENVIRONMENT" ]; then
        query="$query&environment=$(jq -rn --arg v "$VERIFY_ENVIRONMENT" '$v|@uri')"
    fi
    echo "Waiting for a healthy deployment to report $version${VERIFY_ENVIRONMENT:+ in $VERIFY_ENVIRONMENT} (up to ${wait_seconds}s)..."
    while true; do
        STATUS_RESPONSE=$(curl -s -H "X-API-Key: $API_KEY" "$BASE_URL/app/$APP_ID/release_status?$query")
        STATUS=$(echo "$STATUS_RESPONSE" | jq -r '.status // empty' 2>/dev/null)
        MESSAGE=$(echo "$STATUS_RESPONSE" | jq -r '.message // .error // empty' 2>/dev/null)
        if [ -z "$STATUS" ]; then
            echo "Error: could not read the release status. Response: $STATUS_RESPONSE" >&2
            exit 1
        fi
        echo "[$STATUS] $MESSAGE"
        case "$STATUS" in
            verified)
                if [ -z "$REQUIRE_COMMIT" ] || [ "$(echo "$STATUS_RESPONSE" | jq -r '.commit_verified')" == "true" ]; then
                    return 0
                fi
                echo "The version matches; waiting for a deployment to report the released commit too." ;;
            unmonitored|skipped|untracked|withdrawn)
                exit 1 ;;
        esac
        if [ "$(date +%s)" -ge "$deadline" ]; then
            echo "Error: $version was not verified in time." >&2
            echo "$STATUS_RESPONSE" | jq -r '.deployments[]? | "  \(.environment) · \(.name): \(.version // "no version") \(.commit // "no commit") (\(.health))"' >&2
            exit 1
        fi
        sleep "$poll"
    done
}

# Main script execution
if [ -n "$VERIFY_VERSION" ]; then
    verify_version "$VERIFY_VERSION"
    exit 0
fi
update_version
if [ -n "$WAIT_VERIFIED" ]; then
    verify_version "$NEW_VERSION"
fi
