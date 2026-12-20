"""Talk to Ria yourself, through the browser's microphone. ./talk.sh --version final

Starts the agent and a page that is just another caller: it speaks the protocol in INTERFACE.md.
"""
import argparse
import asyncio
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agent.versions import ROOT, resolve
from lab.batch import start_server

PAGE = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Call with Ria</title>
<style>body{font:17px/1.5 system-ui;max-width:640px;margin:3rem auto;padding:0 1.2rem;color:#1c2430;background:#fafaf8}
button{font:inherit;font-weight:600;padding:.8rem 1.8rem;border:0;border-radius:8px;background:#0b5c57;color:#fff;cursor:pointer}button.on{background:#a3261f}
#s{margin:1.2rem 0;font-weight:600}pre{background:#fff;border:1px solid #dcdcd4;border-radius:8px;padding:1rem;white-space:pre-wrap;font-size:14px}
details{margin-top:1.5rem}textarea{width:100%;height:16rem;font:13px/1.4 ui-monospace,monospace}</style>
<h1>Call with Ria</h1><p>You are the customer. Press the button, say hello, and talk as you would on the phone. Headphones work best.</p>
<button id=b>Pick up the phone</button><div id=s role=status>Ready. Version __VERSION__.</div><pre id=a>Things Ria does for you will appear here.</pre>
<details><summary>Customer details Ria gets (you can edit them)</summary><textarea id=l aria-label="Customer details">__LEAD__</textarea></details>
<script>
const W=`class M extends AudioWorkletProcessor{constructor(){super();this.b=[]}process(i){const c=i[0][0];if(c){this.b.push(...c);while(this.b.length>=640){this.port.postMessage(new Float32Array(this.b.splice(0,640)))}}return true}}
registerProcessor('mic',M);
class P extends AudioWorkletProcessor{constructor(){super();this.q=[];this.i=0;this.port.onmessage=e=>{if(e.data==='clear'){this.q=[];this.i=0}else this.q.push(e.data)}}
process(_,o){const c=o[0][0];for(let k=0;k<c.length;k++){if(!this.q.length){c[k]=0;continue}c[k]=this.q[0][this.i++];if(this.i>=this.q[0].length){this.q.shift();this.i=0}}return true}}
registerProcessor('play',P);`;
const $=i=>document.getElementById(i);let ws,ctx,mic;
async function stop(t){$('s').textContent=t;$('b').textContent='Pick up the phone';$('b').className='';if(mic)mic.getTracks().forEach(x=>x.stop());if(ctx)setTimeout(c=>c.close(),300,ctx);ws=ctx=mic=null}
$('b').onclick=async()=>{
 if(ws){ws.send(JSON.stringify({type:'hangup'}));ws.close();return}
 let lead;try{lead=JSON.parse($('l').value)}catch(e){$('s').textContent='The customer details are not valid JSON.';return}
 try{mic=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})}catch(e){$('s').textContent='The browser did not allow the microphone: '+e.message;return}
 ctx=new AudioContext({sampleRate:16000});await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([W],{type:'text/javascript'})));
 const play=new AudioWorkletNode(ctx,'play',{numberOfInputs:0,outputChannelCount:[1]}),m=new AudioWorkletNode(ctx,'mic');play.connect(ctx.destination);
 const id='manual-'+new Date().toISOString().replace(/\\D/g,'').slice(0,14);let end='You hung up.';
 ws=new WebSocket('__WS__');ws.binaryType='arraybuffer';$('b').textContent='Hang up';$('b').className='on';$('a').textContent='';$('s').textContent='Connecting...';
 ws.onopen=()=>{ws.send(JSON.stringify({type:'start',call_id:id,lead}));$('s').textContent='Connected. Say hello.';
  m.port.onmessage=e=>{if(ws&&ws.readyState===1){const p=new Int16Array(e.data.length);e.data.forEach((v,i)=>p[i]=Math.max(-1,Math.min(1,v))*32767);ws.send(p.buffer)}};ctx.createMediaStreamSource(mic).connect(m)};
 ws.onmessage=e=>{if(e.data instanceof ArrayBuffer){play.port.postMessage(Float32Array.from(new Int16Array(e.data),v=>v/32768));return}
  const d=JSON.parse(e.data);if(d.type==='clear')play.port.postMessage('clear');if(d.type==='action')$('a').textContent+=d.name+' '+JSON.stringify(d.args,null,1)+'\\n';if(d.type==='end')end='Ria ended the call ('+d.outcome+').'};
 ws.onclose=()=>stop(end+' Saved in calls/'+id+'/');
};
</script></html>"""


async def main(version, port):
    proc, url = await start_server(version)
    lead = json.dumps(json.loads((ROOT / "data/lead.json").read_text())["lead"], ensure_ascii=False, indent=1).replace("&", "&amp;").replace("<", "&lt;")
    html = PAGE.replace("__WS__", url).replace("__LEAD__", lead).replace("__VERSION__", resolve(version)).encode()

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/" else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html if self.path == "/" else b"")

        def log_message(self, *a):
            pass

    web = ThreadingHTTPServer(("localhost", port), H)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    print(f"Open http://localhost:{port} (Ctrl+C to stop). Agent: {url}", flush=True)
    webbrowser.open(f"http://localhost:{port}")
    try:
        await proc.wait()
    finally:
        if proc.returncode is None:
            proc.terminate()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="final")
    ap.add_argument("--port", type=int, default=8790)
    a = ap.parse_args()
    try:
        asyncio.run(main(a.version, a.port))
    except KeyboardInterrupt:
        pass
