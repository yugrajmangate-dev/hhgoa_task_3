import { useState } from "react";
import { ArrowUpRight, Blocks, CheckCircle2, Fingerprint, LoaderCircle, Search, ShieldCheck } from "lucide-react";
import { anchorDiscovery, searchFaceOnWeb, verifyDiscovery, type DiscoveryAnchor, type DiscoveryVerification, type PipelineSearch, type WebDiscovery } from "../../api/client";
import { readableError } from "../../utils/errors";
import { FaceCapture } from "../FaceCapture";

export function VerificationPipeline({ token }: { token: string }) {
  const [image, setImage] = useState<File | null>(null);
  const [search, setSearch] = useState<PipelineSearch | null>(null);
  const [selected, setSelected] = useState<WebDiscovery | null>(null);
  const [anchor, setAnchor] = useState<DiscoveryAnchor | null>(null);
  const [verification, setVerification] = useState<DiscoveryVerification | null>(null);
  const [busy, setBusy] = useState<"search" | "anchor" | "verify" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function runSearch() {
    if (!image) return;
    setBusy("search"); setError(null); setSearch(null); setSelected(null); setAnchor(null); setVerification(null);
    try {
      const response = await searchFaceOnWeb(token, image);
      setSearch(response); setSelected(response.results[0] || null);
    } catch (caught) { setError(readableError(caught)); }
    finally { setBusy(null); }
  }

  async function runAnchor() {
    if (!selected) return;
    setBusy("anchor"); setError(null);
    try { setAnchor(await anchorDiscovery(token, selected.id)); }
    catch (caught) { setError(readableError(caught)); }
    finally { setBusy(null); }
  }

  async function runVerify() {
    if (!selected) return;
    setBusy("verify"); setError(null);
    try { setVerification(await verifyDiscovery(token, selected.id)); }
    catch (caught) { setError(readableError(caught)); }
    finally { setBusy(null); }
  }

  return <section className="admin-section pipeline-page">
    <div className="section-heading"><div><p className="eyebrow text-mint">Task 3 · End-to-end</p><h1>Verification pipeline</h1><p>Detect one face, perform a live Google Lens search, and anchor the selected web result on-chain.</p></div><div className="pipeline-provider"><span className="status-dot" /> Google Lens + Hardhat</div></div>
    <div className="pipeline-steps"><span className={search ? "complete" : "active"}><b>1</b> Face scan</span><i /><span className={selected ? "complete" : search ? "active" : ""}><b>2</b> Web match</span><i /><span className={verification?.verified ? "complete" : anchor ? "active" : ""}><b>3</b> Chain proof</span></div>
    <div className="pipeline-capture-panel">
      <div><p className="eyebrow">Input</p><h2>Scan a face</h2><p>Use a photo that also appears in a real public post. Exactly one face must be visible.</p></div>
      <div><FaceCapture value={image} onChange={(file) => { setImage(file); setSearch(null); setSelected(null); setAnchor(null); setVerification(null); }} disabled={busy !== null} title="Choose the face scan" description="The detected face is cropped before live reverse-image search." /><button type="button" className="button-primary pipeline-action" disabled={!image || busy !== null} onClick={runSearch}>{busy === "search" ? <LoaderCircle className="animate-spin" size={18} /> : <Search size={18} />}{busy === "search" ? "Searching the live web…" : "Detect face and search web"}</button></div>
    </div>
    {error && <div className="auth-error" role="alert"><Fingerprint size={19} /><div><strong>Pipeline stopped</strong><p>{error}</p></div></div>}
    {search && <section className="pipeline-results"><div className="pipeline-result-heading"><div><p className="eyebrow text-mint">Live results</p><h2>{search.result_count} visual matches discovered</h2><p>Face: {search.face_provider} · Search: {search.search_provider}</p></div><CheckCircle2 size={25} /></div><div className="web-result-grid">{search.results.map((result) => <button type="button" key={result.id} className={`web-result ${selected?.id === result.id ? "selected" : ""}`} onClick={() => { setSelected(result); setAnchor(null); setVerification(null); }}>{result.image_url ? <img src={result.image_url} alt="" /> : <span className="web-result-placeholder"><Search size={22} /></span>}<span><small>{result.source}{result.exact_match ? " · exact match" : ""}</small><strong>{result.title}</strong><em>Open source <ArrowUpRight size={12} /></em></span></button>)}</div></section>}
    {selected && <section className="pipeline-proof"><div><p className="eyebrow">Selected evidence</p><h2>{selected.title}</h2><a href={selected.source_url} target="_blank" rel="noreferrer">{selected.source_url} <ArrowUpRight size={13} /></a><div className="hash-strip"><span>SHA-256 metadata fingerprint</span><code>{selected.content_hash}</code></div></div><div className="pipeline-proof-actions">{!anchor ? <button className="button-primary" type="button" disabled={busy !== null} onClick={runAnchor}>{busy === "anchor" ? <LoaderCircle className="animate-spin" size={18} /> : <Blocks size={18} />}Anchor selected result</button> : <><div className="chain-receipt"><CheckCircle2 size={18} /><span><strong>Transaction confirmed</strong><small>Block #{anchor.block_number} · {anchor.tx_hash.slice(0, 18)}…</small></span></div><button className="button-secondary" type="button" disabled={busy !== null} onClick={runVerify}>{busy === "verify" ? <LoaderCircle className="animate-spin" size={17} /> : <ShieldCheck size={17} />}Read chain and verify</button></>}</div></section>}
    {verification && <div className={`verification-banner ${verification.verified ? "verified" : "mismatch"}`}><ShieldCheck size={27} /><div><strong>{verification.verified ? "Integrity verified" : "Integrity mismatch"}</strong><p>The locally recomputed fingerprint {verification.verified ? "matches" : "does not match"} the on-chain record.</p><code>{verification.on_chain_hash || "No on-chain hash"}</code></div></div>}
  </section>;
}
