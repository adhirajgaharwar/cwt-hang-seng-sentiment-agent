"""Layer 4 - Presentation: simple web UI (Python standard library only).

Run:  python3 -m sentiment_agent.server [--port 8080]
Then open http://localhost:8080 in a browser.

Endpoints:
  GET /                    query page (query box + 3 example questions)
  GET /api/query?q=...     JSON answer
  GET /api/assets          tracked assets
  GET /api/backtest?symbol=9988.HK   out-of-sample backtest
  GET /report              visual HTML report (regenerated live)
"""

import argparse
import json
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sentiment_agent.config import ASSETS  # noqa: E402
from sentiment_agent.predict import backtest_price  # noqa: E402
from sentiment_agent.prices import get_price_history  # noqa: E402
from sentiment_agent.query import answer  # noqa: E402
from sentiment_agent.report import build_visual_report  # noqa: E402

EXAMPLES = [
    "What is the sentiment on Alibaba (9988.HK) this week?",
    "Compare sentiment on Tencent vs. Alibaba over the past month",
    "What are traders saying about Hang Seng's tech sector today?",
]

INDEX_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Hang Seng Sentiment Agent</title>
<style>
body{font-family:system-ui,Arial,sans-serif;max-width:900px;margin:2em auto;padding:0 1em;color:#222}
input[type=text]{width:70%;padding:8px;font-size:15px}
button{padding:8px 14px;font-size:15px;cursor:pointer}
pre{background:#f6f6f6;padding:12px;overflow:auto;font-size:13px}
.live{background:#2e7d32;color:#fff;padding:1px 6px;border-radius:3px;font-size:11px}
.sample{background:#ef6c00;color:#fff;padding:1px 6px;border-radius:3px;font-size:11px}
table{border-collapse:collapse;width:100%;margin-top:1em}
th,td{border:1px solid #ccc;padding:7px;text-align:left;font-size:14px}
th{background:#f0f0f0}
.note{background:#fff8e1;border:1px solid #ffe082;padding:10px;margin:1em 0}
</style></head><body>
<h1>Hang Seng Sentiment Agent</h1>
<p>Ask about Hang Seng (and Korea Exchange) stocks. Sentiment comes from
news and social posts in English, Chinese and Korean; prices come from
Yahoo Finance. <a href="/report">Visual report</a></p>
<form onsubmit="ask();return false">
<input type="text" id="q" placeholder="e.g. What is the sentiment on Alibaba (9988.HK) this week?" size="70">
<button type="submit">Ask</button></form>
<p>Examples:</p>
<ul>
<li><a href="#" onclick="setQ(0);return false">What is the sentiment on Alibaba (9988.HK) this week?</a></li>
<li><a href="#" onclick="setQ(1);return false">Compare sentiment on Tencent vs. Alibaba over the past month</a></li>
<li><a href="#" onclick="setQ(2);return false">What are traders saying about Hang Seng's tech sector today?</a></li>
</ul>
<div class="note"><b>Data honesty:</b> sources marked
<span class="sample">SAMPLE DATA</span> are clearly-labelled sample posts, used
only because the live source (Reddit, LIHKG, Xueqiu, Naver boards) is
blocked from this machine. They are never presented as real trader posts.
See README.md for the full limitations table.</div>
<div id="out"></div>
<script>
const EXAMPLES = __EXAMPLES_JSON__;
function setQ(i){document.getElementById('q').value=EXAMPLES[i];ask();}
async function ask(){
  const q=document.getElementById('q').value;
  const out=document.getElementById('out');
  out.innerHTML='<p>Analysing...</p>';
  const r=await fetch('/api/query?q='+encodeURIComponent(q));
  const d=await r.json();
  let h='<h2>'+d.sentiment.replace(/_/g,' ')+' <small>(confidence '+Math.round(d.confidence*100)+'%, trend: '+d.sentiment_trend+')</small></h2>';
  h+='<p>'+d.summary+'</p>';
  if(d.ticker){h+='<p><b>'+d.asset_name+' ('+d.ticker+')</b> - price '+d.current_price+' '+ (d.currency||'') +' - direction '+d.direction+' - support '+d.support+' / resistance '+d.resistance+' - predicted n+1: '+(d.prediction&&d.prediction.predicted_price)+' ('+(d.prediction&&d.prediction.predicted_change_pct)+'%)</p>';}
  h+='<h3>Sources</h3><table><tr><th>Source</th><th>Sentiment</th><th>Posts</th><th>Data</th></tr>';
  for(const s of d.sources){h+='<tr><td>'+s.source+'</td><td>'+s.sentiment+' ('+s.score+')</td><td>'+s.post_count+'</td><td>'+(s.data_status==='live'?'<span class="live">LIVE</span>':'<span class="sample">SAMPLE DATA</span>')+'</td></tr>';}
  h+='</table><h3>Key topics</h3><p>'+(d.key_topics||[]).join(', ')+'</p>';
  h+='<h3>Raw JSON</h3><pre>'+JSON.stringify(d,null,2)+'</pre>';
  out.innerHTML=h;
}
</script></body></html>
"""
INDEX_HTML = INDEX_HTML.replace("__EXAMPLES_JSON__", json.dumps(EXAMPLES))


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, content_type="text/html; charset=utf-8", status=200):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):  # noqa: N802 - http.server naming
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        if parsed.path == "/":
            self._send(INDEX_HTML)
        elif parsed.path == "/api/query":
            query = params.get("q", [""])[0]
            if not query.strip():
                self._send(json.dumps({"error": "missing q parameter"}), "application/json", 400)
                return
            self._send(json.dumps(answer(query), ensure_ascii=False), "application/json")
        elif parsed.path == "/api/assets":
            self._send(
                json.dumps(
                    {s: {"name": a["name"], "exchange": a["exchange"], "sector": a["sector"]} for s, a in ASSETS.items()},
                    ensure_ascii=False,
                ),
                "application/json",
            )
        elif parsed.path == "/api/backtest":
            symbol = params.get("symbol", ["9988.HK"])[0]
            bars, _meta, note = get_price_history(symbol)
            if not bars:
                self._send(json.dumps({"error": note}), "application/json", 404)
                return
            self._send(json.dumps({"ticker": symbol, "backtest": backtest_price(bars)}), "application/json")
        elif parsed.path == "/report":
            self._send(build_visual_report(live=True))
        else:
            self._send("Not found", "text/plain", 404)

    def log_message(self, fmt, *args):  # keep the console quiet
        sys.stderr.write("[server] %s - %s\n" % (self.address_string(), fmt % args))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Hang Seng sentiment agent web UI")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Hang Seng Sentiment Agent running at http://{args.host}:{args.port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
