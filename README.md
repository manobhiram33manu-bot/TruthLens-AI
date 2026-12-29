# TruthLens AI — Complete Evidence-Discovery Mini Project

A Flask application with pasted-text, public URL and TXT input; article extraction; live related-coverage discovery through Google News RSS; evidence links and relevance indicators; conservative evidence labels; local history; CSV/Excel exports; responsive dashboard; and a health endpoint.

## Windows setup
1. Extract the ZIP.
2. Open the `TruthLens_AI_Complete` folder in VS Code.
3. Terminal → New Terminal.
4. Run:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   python app.py
   ```
5. Open http://127.0.0.1:5000

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal and activate again.

## Features
- Analyze pasted headline/article, public article URL or `.txt` file.
- Extract article title and body from accessible HTML pages.
- Search Google News RSS for related coverage without requiring an API key.
- Display linked results, publisher name, date (when supplied), keyword overlap and a heuristic publisher indicator.
- Conservative labels: SUPPORTED (multiple results from recognised publisher/domain indicators), POSSIBLE MATCH, UNVERIFIED.
- History saved locally to `storage/history.json`; CSV and XLSX export.
- `/api/health` service status endpoint.

## Important research integrity note
This application is an evidence-discovery and preliminary credibility-screening tool, not an authoritative fact-checker. Search results are leads. Publisher recognition and keyword overlap are heuristics, not source authentication or claim-level entailment. `SUPPORTED` means corroborating coverage was retrieved; it does not prove every sentence. Low/no matches never imply that a story is false. Always manually inspect linked evidence and compare dates, entities and specific claims. RSS availability and article-site access depend on network conditions and publisher restrictions.

## Technical design
Flask routes → input validation / URL extraction → Google News RSS retrieval → token-overlap ranking and publisher-indicator heuristic → transparent evidence panel → local JSON history / export.

## Security and limitations
- URL fetch blocks private, loopback and non-global IP destinations to reduce SSRF risk.
- Only HTML article pages are extracted; paywalls, JavaScript-only sites and anti-bot pages may fail.
- No login, cloud database, video transcription, multilingual NLP or definitive contradiction detection is claimed.
- For public deployment, configure a strong `SECRET_KEY`, HTTPS, rate limiting, request limits and a production WSGI server.
- Google News RSS is a public discovery endpoint and may change or rate-limit. No guarantee of completeness.

## Suggested viva explanation
“TruthLens accepts news text, a public article URL or a TXT file. It extracts the article and searches related coverage through Google News RSS. It ranks returned results using keyword overlap and displays the source links, publisher and date where available. It uses conservative evidence labels and keeps unsupported claims unverified. It is an evidence-discovery aid, not an automated authority that declares truth.”
