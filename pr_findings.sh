#!/usr/bin/env bash
# Sweep EVERY surface a PR finding can hide on, and print one normalized JSON blob.
#
#   ./pr_findings.sh <pr-number|pr-url> [owner/repo]
#   ./pr_findings.sh 162
#   ./pr_findings.sh https://github.com/gg-engineering/meAppTest/pull/162
#
# Why a script: findings have hidden on three different surfaces across three rounds of one PR.
# A "new top-level threads" query misses replies inside already-closed threads; an inline-comments
# query misses findings that exist only in a review summary body. Re-deriving this by hand each
# round is how reviewers end up saying "you missed one".
#
# Output shape:
#   { pr, repo, headSha,
#     threads:  [ {threadId, rootCommentId, path, line, isResolved, isOutdated,
#                  author, body, replyCount, lastReplyAuthor, lastReplyAt} ],
#     reviews:  [ {author, state, submittedAt, body} ],     # summary bodies only, non-empty
#     comments: [ {author, createdAt, body} ],              # top-level PR conversation
#     authors:  [ "login", ... ] }
#
# `line` falls back to originalLine when GitHub nulls it out (happens on every outdated thread).
set -euo pipefail

command -v gh >/dev/null || { echo "gh CLI not found" >&2; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "gh not authenticated — run: gh auth login" >&2; exit 1; }

RAW="${1:?usage: pr_findings.sh <pr-number|pr-url> [owner/repo]}"
REPO="${2:-}"

# A URL carries its own repo; a bare number needs one (falls back to the cwd's repo).
if [[ "$RAW" =~ ^https?://github\.com/([^/]+)/([^/]+)/pull/([0-9]+) ]]; then
  REPO="${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
  PR="${BASH_REMATCH[3]}"
elif [[ "$RAW" =~ ^[0-9]+$ ]]; then
  PR="$RAW"
else
  echo "Not a PR number or github.com PR URL: $RAW" >&2; exit 1
fi
[[ -n "$REPO" ]] || REPO="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
OWNER="${REPO%%/*}"; NAME="${REPO##*/}"

HEAD_SHA="$(gh api "repos/$REPO/pulls/$PR" --jq '.head.sha')"

# --- Surface 1+2: review threads (inline comments AND every reply inside them) via GraphQL.
# REST cannot report isResolved, and cannot resolve a thread — only GraphQL can, and only GraphQL
# exposes the threadId the resolve mutation needs.
THREADS="$(gh api graphql -f query='
query($owner:String!,$name:String!,$pr:Int!,$cursor:String){
  repository(owner:$owner,name:$name){
    pullRequest(number:$pr){
      reviewThreads(first:100, after:$cursor){
        pageInfo{ hasNextPage endCursor }
        nodes{
          id isResolved isOutdated path line originalLine
          comments(first:100){ nodes{ databaseId author{login} body createdAt } } } } } } }' \
  -f owner="$OWNER" -f name="$NAME" -F pr="$PR" --paginate \
  --jq '[ .data.repository.pullRequest.reviewThreads.nodes[]
          | { threadId: .id,
              rootCommentId: .comments.nodes[0].databaseId,
              path: .path,
              line: (.line // .originalLine),
              isResolved: .isResolved,
              isOutdated: .isOutdated,
              author: .comments.nodes[0].author.login,
              body: .comments.nodes[0].body,
              replyCount: ((.comments.nodes|length) - 1),
              lastReplyAuthor: (if (.comments.nodes|length) > 1 then .comments.nodes[-1].author.login else null end),
              lastReplyAt:     (if (.comments.nodes|length) > 1 then .comments.nodes[-1].createdAt else null end),
              allComments: [ .comments.nodes[] | {author: .author.login, body: .body, createdAt: .createdAt} ] } ]' \
  | jq -s 'add // []')"

# --- Surface 3: review summary bodies. A finding living only here has no inline anchor and is the
# single most-missed kind.
REVIEWS="$(gh api "repos/$REPO/pulls/$PR/reviews" --paginate \
  --jq '[ .[] | select(.body != null and .body != "")
          | {author: .user.login, state: .state, submittedAt: .submitted_at, body: .body} ]' \
  | jq -s 'add // []')"

# --- Surface 4: top-level PR conversation comments.
COMMENTS="$(gh api "repos/$REPO/issues/$PR/comments" --paginate \
  --jq '[ .[] | {author: .user.login, createdAt: .created_at, body: .body} ]' \
  | jq -s 'add // []')"

jq -n --arg pr "$PR" --arg repo "$REPO" --arg sha "$HEAD_SHA" \
      --argjson threads "$THREADS" --argjson reviews "$REVIEWS" --argjson comments "$COMMENTS" '
{ pr: ($pr|tonumber), repo: $repo, headSha: $sha,
  threads: $threads, reviews: $reviews, comments: $comments,
  authors: ( [ ($threads[].author), ($threads[].allComments[].author),
               ($reviews[].author), ($comments[].author) ] | unique ) }'
