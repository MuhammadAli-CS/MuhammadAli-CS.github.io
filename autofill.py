"""
Job application autofill for Greenhouse, Ashby and Lever (other sites: best effort).

It opens each job in Microsoft Edge, fills every field it can from profile.json
and an optional per-job answers file, attaches the resume, outlines what it
filled (green) and what still needs you (red), and leaves the tab open.

It submits only when auto_submit is on in profile.json or you pass --submit, and even then it refuses to submit
a page with a CAPTCHA, an unfilled required field, or an answer placeholder.
It never tries to solve or get around CAPTCHAs or bot checks: it stops and
tells you.

Usage (from this folder, in PowerShell):
    python autofill.py https://job-boards.greenhouse.io/acme/jobs/123
    python autofill.py URL --answers answers/acme-ml-intern.md --resume swe
    python autofill.py jobs.csv                 # many jobs, one tab each
    python autofill.py jobs.csv --submit        # submit the clean ones
    python autofill.py URL --dump               # only list the questions
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import difflib
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, Page, Frame, Error as PWError

HERE = Path(__file__).resolve().parent
LOG_CSV = HERE / "applied.csv"
RUNS = HERE / "runs"
DEFAULT_PROFILE_DIR = Path(os.environ.get("LOCALAPPDATA", str(HERE))) / "autofill-edge-profile"

# ----------------------------------------------------------------------------
# Field discovery (runs inside the page / each frame)
# ----------------------------------------------------------------------------
COLLECT_JS = r"""
(startId) => {
  let n = startId;
  const out = [];
  const T = el => (el ? (el.innerText || el.textContent || '') : '').replace(/\s+/g, ' ').trim();
  const visible = el => {
    if (!el) return false;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 || r.height > 0;
  };
  const tag = el => { if (!el.dataset.af) el.dataset.af = String(n++); return el.dataset.af; };
  const isReq = (el, label) => !!(el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$|\*\s*\||\(required\)/i.test(label || ''));

  // nearest label-like text that comes before el inside a small ancestor
  function containerLabel(el, exclude) {
    let p = el.parentElement;
    for (let i = 0; i < 5 && p; i++, p = p.parentElement) {
      if (p.tagName === 'FORM' || p.tagName === 'BODY') break;
      const cands = [...p.querySelectorAll('legend, label, [class*="label" i], [class*="question" i], [class*="text" i], h3, h4, p, span, div')];
      let best = '';
      for (const c of cands) {
        if (c.contains(el) || c.querySelector('input, textarea, select, button')) continue;
        if (!(c.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)) continue;
        const t = T(c);
        if (t && t.length > 1 && t.length < 600 && !(exclude || []).includes(t)) best = best && c.contains(best.el) ? best : { el: c, t };
      }
      if (best) return best.t;
    }
    return '';
  }
  const ownText = lab => { const c = lab.cloneNode(true); c.querySelectorAll('input, select, textarea, option, button, ul').forEach(x => x.remove()); return T(c); };

  function labelOf(el) {
    const parts = [];
    const lb = el.getAttribute('aria-labelledby');
    if (lb) lb.split(/\s+/).forEach(id => { const l = document.getElementById(id); if (l) parts.push(T(l)); });
    if (el.id) { const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]'); if (l) parts.push(ownText(l)); }
    const wrap = el.closest('label'); if (wrap) parts.push(ownText(wrap));
    if (el.getAttribute('aria-label')) parts.push(el.getAttribute('aria-label'));
    if (!parts.join('').trim()) parts.push(containerLabel(el));
    if (!parts.join('').trim() && el.placeholder) parts.push(el.placeholder);
    if (!parts.join('').trim() && el.name) parts.push(el.name.replace(/[_\[\]]+/g, ' '));
    return [...new Set(parts.filter(Boolean))].join(' | ').slice(0, 600);
  }

  // text-like inputs, textareas, selects, comboboxes, files
  const inputs = document.querySelectorAll('input, textarea, select');
  const groups = {};
  for (const el of inputs) {
    const type = (el.type || el.tagName).toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset', 'search'].includes(type)) continue;
    if (type === 'file') {
      // file inputs are usually hidden behind a button: judge by container
      const box = el.closest('[class*="upload" i], [class*="file" i], [class*="field" i], fieldset, li') || el.parentElement;
      const boxLabel = box ? [...box.querySelectorAll('label, legend, [class*="label" i], [id*="label" i]')].map(T).filter(t => t && !/^(attach|upload|browse|choose file|drop|or|enter manually)/i.test(t)).join(' ') : '';
      const lab = [el.id, el.name, el.getAttribute('aria-label'), boxLabel, containerLabel(el)].filter(Boolean).join(' | ').slice(0, 300);
      out.push({ id: tag(el), kind: 'file', label: lab, required: isReq(el, lab), filled: el.files && el.files.length > 0 });
      continue;
    }
    if (!visible(el)) continue;
    // helper inputs that dropdown widgets hide for form validation
    if (el.getAttribute('aria-hidden') === 'true' || (el.tabIndex === -1 && getComputedStyle(el).opacity === '0')) continue;
    if (type === 'radio' || type === 'checkbox') {
      const key = el.name ? 'n:' + el.name : 'f:' + tag(el.closest('fieldset') || el.parentElement.parentElement);
      (groups[key] = groups[key] || []).push(el);
      continue;
    }
    const role = el.getAttribute('role');
    const combo = role === 'combobox' || el.getAttribute('aria-autocomplete') === 'list' || !!el.closest('[class*="select__control" i]');
    const lab = labelOf(el);
    out.push({
      id: tag(el), kind: el.tagName === 'SELECT' ? 'select' : (el.tagName === 'TEXTAREA' ? 'textarea' : (combo ? 'combobox' : 'text')),
      type, label: lab, required: isReq(el, lab),
      filled: el.tagName === 'SELECT' ? (el.selectedIndex > 0 && T(el.options[el.selectedIndex]) !== '' && !/^select|^choose|^--/i.test(T(el.options[el.selectedIndex])))
             : (combo ? !!(el.value || (el.closest('[class*="select__control" i]') && el.closest('[class*="select__control" i]').querySelector('[class*="single-value" i], [class*="multi-value" i]'))) : !!el.value),
      options: el.tagName === 'SELECT' ? [...el.options].map(o => T(o)).filter(Boolean) : undefined,
    });
  }
  for (const key in groups) {
    const els = groups[key];
    const opts = els.map(e => labelOf(e) || e.value);
    const fs = els[0].closest('fieldset');
    let q = fs && fs.querySelector('legend') ? T(fs.querySelector('legend')) : '';
    if (!q) {
      // nearest ancestor holding all options, then its label text
      let anc = els[0].parentElement;
      while (anc && !els.every(e => anc.contains(e))) anc = anc.parentElement;
      q = anc ? containerLabel(els[0].closest('label') || els[0], opts) : '';
      if (anc && (!q || opts.includes(q))) {
        let p = anc;
        for (let i = 0; i < 4 && p && (!q || opts.includes(q)); i++, p = p.parentElement) q = containerLabel(p, opts);
      }
    }
    if (els.length === 1 && opts[0] && opts[0].length > 3 && !(fs && fs.querySelector('legend'))) q = opts[0];
    out.push({
      id: els.map(tag).join(','), kind: els[0].type, label: q, options: opts,
      required: els.some(e => e.required) || /\*/.test(q), filled: els.some(e => e.checked),
    });
  }
  // Ashby-style Yes/No button pairs
  for (const box of document.querySelectorAll('div, fieldset')) {
    const kids = [...box.children].filter(c => c.tagName === 'BUTTON');
    if (kids.length !== 2 || box.dataset.afyn) continue;
    const names = kids.map(T);
    if (!(names[0] === 'Yes' && names[1] === 'No')) continue;
    box.dataset.afyn = '1';
    const q = containerLabel(box, names);
    const sel = kids.some(k => /active|selected|checked/i.test(k.className) || k.getAttribute('aria-pressed') === 'true');
    out.push({ id: kids.map(tag).join(','), kind: 'buttons', label: q, options: names, required: /\*/.test(q), filled: sel });
  }
  return { fields: out, next: n };
}
"""

CAPTCHA_JS = r"""
() => {
  const hits = [];
  for (const f of document.querySelectorAll('iframe')) {
    const s = (f.src || '') + ' ' + (f.title || '');
    if (/hcaptcha|recaptcha|turnstile|challenges\.cloudflare|arkoselabs|funcaptcha/i.test(s)) {
      const r = f.getBoundingClientRect();
      // invisible reCAPTCHA badges are tiny/offscreen; only flag ones a person must solve
      if (r.width > 60 && r.height > 60) hits.push(s.slice(0, 80));
    }
  }
  if (/verify you are human|are you a robot|press and hold/i.test(document.body ? document.body.innerText.slice(0, 5000) : '')) hits.push('challenge text');
  return hits;
}
"""

MARK_JS = r"""
([ids, color]) => { for (const id of ids) { const el = document.querySelector('[data-af="' + id + '"]'); if (!el) continue;
  const t = (el.type === 'radio' || el.type === 'checkbox' || el.type === 'file') ? (el.closest('fieldset, div') || el) : el;
  t.style.outline = '3px solid ' + color; t.style.outlineOffset = '2px'; } }
"""

# ----------------------------------------------------------------------------
# Answer matching
# ----------------------------------------------------------------------------
STOP = set("a an the and or of to in for on at is are you your with do does did what which how why this that be by as any we our us please".split())


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"\*|\(required\)|\(optional\)", " ", s)
    return re.sub(r"[^a-z0-9+#' ]+", " ", s).strip()


def tokens(s: str) -> set[str]:
    return {w for w in norm(s).split() if w not in STOP and len(w) > 1}


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    jac = len(ta & tb) / len(ta | tb)
    cover = len(ta & tb) / min(len(ta), len(tb))
    seq = difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()
    return max(jac, 0.8 * cover if min(len(ta), len(tb)) >= 3 else 0, seq)


def parse_answers(path: Path | None) -> dict[str, str]:
    """'## Question' headings with the answer underneath, plus '- Question: answer' bullets."""
    if not path:
        return {}
    text = path.read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for m in re.finditer(r"^##+\s*(.+?)\s*\n(.*?)(?=^##+\s|\Z)", text, re.S | re.M):
        q, body = m.group(1).strip(), m.group(2).strip()
        bullets = re.findall(r"^\s*[-*]\s+([^:\n]{3,120}):\s+(.+)$", body, re.M)
        if bullets and len(bullets) * 2 >= len([l for l in body.splitlines() if l.strip()]):
            for k, v in bullets:
                out[k.strip()] = v.strip()
        elif body:
            out[q] = body
    return out


def bracket_placeholder(ans: str) -> bool:
    return bool(re.search(r"\[(Ali|TODO|If true|Change|add|fill)[^\]]*\]", ans, re.I))


class Brain:
    def __init__(self, profile: dict, answers: dict[str, str], resume: str):
        self.p = profile
        self.answers = answers
        self.resume = resume
        today = dt.date.today()
        P = profile
        # (regex on label, value). Order matters: specific before generic.
        self.text_rules: list[tuple[str, str]] = [
            (r"first.*name|given name|^first\b", P["first_name"]),
            (r"last.*name|family name|surname", P["last_name"]),
            (r"preferred.*name|nick ?name", P["preferred_name"]),
            (r"e-?mail", P["email"]),
            (r"phone|mobile|cell", P["phone"]),
            (r"linkedin", P["linkedin"]),
            (r"github", P["github"]),
            (r"portfolio|personal (site|website)|website|blog|other (link|url)", P["website"]),
            (r"twitter|x\.com", ""),
            (r"current (company|employer)|^company$|organization", P["current_company"]),
            (r"current (title|role|position)|job title", P["current_title"]),
            (r"street|address line|^address", P["address"]),
            (r"zip|postal", P["zip"]),
            (r"^city$|\bcity\b", P["city"]),
            (r"state|province|region", P["state"]),
            (r"^country|country of residence", P["country"]),
            (r"location|where are you (based|located)|current residence", P["location"]),
            (r"signature|sign your name|type your (full )?name", P["signature"]),
            (r"today'?s date|^date$|date signed", today.strftime("%m/%d/%Y")),
            (r"full name|legal name|^name\b|your name", P["full_name"]),
        ]

    # --- matching a question to an answer ---------------------------------
    def from_answers(self, label: str) -> tuple[str, float] | None:
        best, score = None, 0.0
        for q, a in self.answers.items():
            s = similarity(label, q)
            if s > score:
                best, score = a, s
        if best is not None and score >= 0.55:
            return best, score
        return None

    def from_qa(self, label: str) -> str | None:
        l = norm(label)
        for item in self.p.get("qa", []):
            if re.search(item["pattern"], l, re.I):
                return item["answer"]
        return None

    def from_text_rules(self, label: str) -> str | None:
        l = norm(label.split("|")[0]) or norm(label)
        for pat, val in self.text_rules:
            if re.search(pat, l, re.I):
                return val
        return None

    def is_eeo(self, label: str) -> bool:
        return bool(re.search(r"gender|sex\b|race|ethnic|hispanic|latino|veteran|disabilit|sexual orientation|transgender|lgbt", label, re.I))

    def answer_for(self, f: dict) -> tuple[str | None, str]:
        """Returns (value, source)."""
        label = f.get("label") or ""
        if not label:
            return None, ""
        hit = self.from_answers(label)
        if hit:
            return hit[0], f"answers ({hit[1]:.2f})"
        if self.is_eeo(label) and self.p.get("eeo") == "decline":
            return "__DECLINE__", "eeo"
        main = label.split("|")[0]
        looks_like_question = "?" in main or re.match(r"\s*(are|do|will|have|is|can|would|please|if)\b", main, re.I)
        if f["kind"] in ("text", "combobox", "select") and not looks_like_question and len(norm(main)) <= 45:
            v = self.from_text_rules(label)
            if v is not None:
                return v, "profile"
        if f["kind"] != "textarea" or len(label) < 80:
            v = self.from_qa(label)
            if v is not None:
                return v, "qa"
        return None, ""


# ----------------------------------------------------------------------------
# Option picking
# ----------------------------------------------------------------------------
DECLINE_RE = re.compile(r"decline|prefer not|don'?t wish|do not wish|not (wish|want) to|choose not|rather not|not to (answer|disclose|self)|i don'?t want", re.I)
AGREE_RE = re.compile(r"\b(i )?(agree|acknowledge|consent|certify|confirm|accept|attest|understand)\b|privacy (policy|notice)|terms", re.I)


def pick_option(options: list[str], value: str) -> int | None:
    if not options:
        return None
    if value == "__DECLINE__":
        for i, o in enumerate(options):
            if DECLINE_RE.search(o):
                return i
        return None
    v = norm(value)
    no = [norm(o) for o in options]
    for i, o in enumerate(no):
        if o == v:
            return i
    if v in ("yes", "no"):
        for i, o in enumerate(no):
            if o.split()[:1] == [v]:
                return i
        return None
    for i, o in enumerate(no):
        if o and (o.startswith(v) or v.startswith(o)):
            return i
    for i, o in enumerate(no):
        if v and v in o:
            return i
    scores = [difflib.SequenceMatcher(None, v, o).ratio() for o in no]
    i = max(range(len(no)), key=lambda k: scores[k])
    return i if scores[i] >= 0.6 else None


# ----------------------------------------------------------------------------
# Filling
# ----------------------------------------------------------------------------
class Filler:
    def __init__(self, page: Page, brain: Brain, verbose: bool = True):
        self.page = page
        self.brain = brain
        self.next_id = 1
        self.report: list[dict] = []
        self.verbose = verbose

    def frames(self) -> list[Frame]:
        return [f for f in self.page.frames if not re.search(r"recaptcha|hcaptcha|turnstile|doubleclick|google\.com/maps", f.url or "")]

    def collect(self) -> list[tuple[Frame, dict]]:
        found = []
        for fr in self.frames():
            try:
                res = fr.evaluate(COLLECT_JS, self.next_id)
            except PWError:
                continue
            self.next_id = res["next"]
            found += [(fr, f) for f in res["fields"]]
        return found

    def captcha(self) -> list[str]:
        hits = []
        for fr in self.page.frames:
            try:
                hits += fr.evaluate(CAPTCHA_JS)
            except PWError:
                pass
        return hits

    def loc(self, fr: Frame, id_: str):
        return fr.locator(f'[data-af="{id_}"]').first

    def note(self, f: dict, status: str, value: str = "", src: str = ""):
        self.report.append({"label": (f.get("label") or "")[:140], "kind": f["kind"], "required": f.get("required"),
                            "status": status, "value": (value or "")[:60].replace("\n", " "), "source": src})

    # files first, since Lever/Ashby parse the resume and overwrite fields
    def attach_files(self):
        files = [(fr, f) for fr, f in self.collect() if f["kind"] == "file"]
        self.resume_needed = any(re.search(r"resume|\bcv\b|curriculum", f["label"], re.I) for _, f in files) or bool(files)
        self.resume_done = False
        first_unknown = True
        for fr, f in files:
            lab = f["label"].lower()
            if "autofill" in lab or "import" in lab:
                self.note(f, "skipped", "", "resume-autofill box")
                continue
            path = None
            ident = " ".join(lab.split(" | ")[:2])  # input id + name are the most reliable hint
            is_resume = bool(re.search(r"resume|\bcv\b|curriculum", lab)) and not re.search(r"cover|letter|transcript", ident)
            if not is_resume and first_unknown and not re.search(r"cover|letter|transcript|portfolio|writing|sample|other|additional", lab):
                is_resume = True  # unlabeled first upload box is the resume on Greenhouse/Lever/Ashby
            first_unknown = False
            if is_resume:
                path = self.brain.resume
            elif re.search(r"transcript", lab):
                path = self.brain.p.get("transcript") or None
            if f.get("filled"):
                self.note(f, "already set")
                self.resume_done |= is_resume
                continue
            if not path:
                self.note(f, "NEEDS YOU" if f["required"] else "left blank", "", "no file for this")
                continue
            if not Path(path).exists():
                self.note(f, "NEEDS YOU", path, "file not found")
                continue
            try:
                self.loc(fr, f["id"]).set_input_files(path, timeout=5000)
                self.note(f, "filled", Path(path).name, "file")
                self.resume_done |= is_resume
            except PWError as e:
                self.note(f, "NEEDS YOU", "", f"upload failed: {str(e)[:60]}")

    def check_resume(self):
        if getattr(self, "resume_needed", False) and not self.resume_done:
            self.report.append({"label": "Resume upload", "kind": "file", "required": True, "status": "NEEDS YOU",
                                "value": "", "source": "resume was not attached"})

    def fill_all(self, dump_only: bool = False):
        fields = self.collect()
        for fr, f in fields:
            if f["kind"] == "file":
                continue
            if dump_only:
                self.note(f, "question")
                continue
            try:
                self.fill_one(fr, f)
            except PWError as e:
                self.note(f, "NEEDS YOU", "", f"error: {str(e).splitlines()[0][:70]}")
        # newly revealed conditional questions (e.g. "If yes, explain")
        if not dump_only:
            seen = {f["id"] for _, f in fields}
            for fr, f in self.collect():
                if f["id"] not in seen and f["kind"] != "file":
                    try:
                        self.fill_one(fr, f)
                    except PWError as e:
                        self.note(f, "NEEDS YOU", "", f"error: {str(e).splitlines()[0][:70]}")

    def fill_one(self, fr: Frame, f: dict):
        kind, label = f["kind"], f.get("label") or ""
        if f.get("filled") and kind not in ("checkbox",):
            # keep what the site or resume parser put there, unless our profile says otherwise
            val, src = self.brain.answer_for(f)
            if not val or src not in ("profile", "answers") or kind in ("combobox", "select", "radio", "buttons"):
                self.note(f, "already set")
                return
        if kind == "checkbox":
            return self.fill_checkboxes(fr, f)
        val, src = self.brain.answer_for(f)
        if val is None or val == "":
            self.note(f, "NEEDS YOU" if f["required"] else "left blank", "", "no answer")
            return
        if bracket_placeholder(val):
            self.note(f, "NEEDS YOU", val, "answer has a placeholder for you")
            return
        if kind in ("text", "textarea"):
            el = self.loc(fr, f["id"])
            el.fill(val)
            el.dispatch_event("blur")
            self.note(f, "filled", val, src)
        elif kind == "select":
            i = pick_option(f["options"], val)
            if i is None:
                self.note(f, "NEEDS YOU", val, f"no option like '{val[:25]}'")
                return
            self.loc(fr, f["id"]).select_option(label=f["options"][i])
            self.note(f, "filled", f["options"][i], src)
        elif kind == "combobox":
            self.fill_combobox(fr, f, val, src)
        elif kind in ("radio", "buttons"):
            ids = f["id"].split(",")
            i = pick_option(f["options"], val)
            if i is None:
                self.note(f, "NEEDS YOU", val, f"no option like '{val[:25]}'")
                return
            el = self.loc(fr, ids[i])
            try:
                el.check(timeout=3000) if kind == "radio" else el.click(timeout=3000)
            except PWError:
                el.click(force=True, timeout=3000)
            self.note(f, "filled", f["options"][i], src)

    def fill_checkboxes(self, fr: Frame, f: dict):
        ids, opts, label = f["id"].split(","), f["options"], f.get("label") or ""
        # single consent box
        if len(ids) == 1:
            text = f"{label} {opts[0]}"
            if AGREE_RE.search(text) and not re.search(r"text|sms|marketing|newsletter|subscribe|future (job|opportunit)|talent (pool|community)", text, re.I):
                self.loc(fr, ids[0]).check(timeout=3000, force=True)
                self.note(f, "filled", "checked", "consent")
            else:
                val, src = self.brain.answer_for(f)
                if val and norm(val).startswith("yes"):
                    self.loc(fr, ids[0]).check(timeout=3000, force=True)
                    self.note(f, "filled", "checked", src)
                else:
                    self.note(f, "NEEDS YOU" if f["required"] else "left blank", "", "unsure, left unticked")
            return
        # multi-select group
        if re.search(r"term|season|semester|availab|when .*(start|intern)|which .*(program|session)", label, re.I):
            pat = re.compile(self.brain.p.get("terms_wanted", "summer 2027"), re.I)
            picked = [i for i, o in enumerate(opts) if pat.search(o)]
            if not picked:  # options without years, e.g. "Summer", "Fall co-op"
                fb = re.compile(self.brain.p.get("terms_fallback", "summer"), re.I)
                picked = [i for i, o in enumerate(opts) if fb.search(o) and not re.search(r"20\d\d", o)]
        else:
            val, src = self.brain.answer_for(f)
            if not val:
                self.note(f, "NEEDS YOU" if f["required"] else "left blank", "", "no answer")
                return
            wanted = [v.strip() for v in re.split(r"[;,\n]", val) if v.strip()] if val != "__DECLINE__" else [val]
            picked = [i for i in (pick_option(opts, w) for w in wanted) if i is not None]
        if f.get("filled"):
            self.note(f, "already set")
            return
        for i in picked:
            self.loc(fr, ids[i]).check(timeout=3000, force=True)
        self.note(f, "filled" if picked else "NEEDS YOU", ", ".join(opts[i] for i in picked), "options")

    def fill_combobox(self, fr: Frame, f: dict, val: str, src: str):
        el = self.loc(fr, f["id"])
        el.click(timeout=3000)
        typed = "" if val == "__DECLINE__" else val
        if typed:
            el.fill("")
            el.type(typed[:40], delay=15)
        time.sleep(0.8)
        opts = fr.locator('[role="option"], [class*="select__option" i]').filter(visible=True)
        texts = [t.strip() for t in opts.all_inner_texts()][:200]
        i = pick_option(texts, val) if texts else None
        if i is None and texts and typed and len(texts) <= 3:
            i = 0  # filtered list; first is the closest match
        if i is not None:
            opts.nth(i).click(timeout=3000)
            self.note(f, "filled", texts[i], src)
        else:
            el.press("Escape")
            self.note(f, "NEEDS YOU", val, "no matching option")

    def mark(self):
        need = {r["label"] for r in self.report if r["status"] == "NEEDS YOU"}
        for fr, f in self.collect():
            if f["kind"] == "file":
                continue
            ids = f["id"].split(",")
            color = "#e53935" if (f.get("label") or "")[:140] in need else ("#43a047" if f.get("filled") else None)
            if color:
                try:
                    fr.evaluate(MARK_JS, [ids, color])
                except PWError:
                    pass


# ----------------------------------------------------------------------------
# Navigation and submit
# ----------------------------------------------------------------------------
def application_url(url: str) -> str:
    u = urlparse(url)
    if u.netloc.endswith("lever.co") and not u.path.rstrip("/").endswith("/apply"):
        return url.split("?")[0].rstrip("/") + "/apply"
    if u.netloc.endswith("ashbyhq.com") and not u.path.rstrip("/").endswith("/application"):
        return url.split("?")[0].rstrip("/") + "/application"
    return url


def open_form(page: Page, url: str, prefetched: bool = False):
    if prefetched:
        page.wait_for_load_state("domcontentloaded", timeout=45000)
    else:
        page.goto(application_url(url), wait_until="domcontentloaded", timeout=45000)
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except PWError:
        pass
    has_form = any(fr.locator("input[type=email], input[type=file], textarea").count() for fr in page.frames)
    if not has_form:
        btn = page.get_by_role("button", name=re.compile(r"^\s*apply( now| for this job)?\s*$", re.I)).or_(
            page.get_by_role("link", name=re.compile(r"^\s*apply( now| for this job)?\s*$", re.I)))
        if btn.count():
            btn.first.click()
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except PWError:
                pass
    time.sleep(1.0)


def submit(page: Page) -> bool:
    for fr in page.frames:
        b = fr.get_by_role("button", name=re.compile(r"submit( application| my application)?|send application|apply", re.I))
        b = b.filter(has_not_text=re.compile(r"linkedin|indeed|resume|autofill", re.I))
        if b.count():
            try:
                b.last.click(timeout=8000)
            except PWError:
                return False
            for _ in range(20):
                time.sleep(0.75)
                body = " ".join(f.locator("body").inner_text()[:4000] for f in page.frames if not f.url.startswith("about:"))
                if re.search(r"thank you|thanks for applying|application (has been )?(received|submitted)|we('ve| have) received", body, re.I):
                    return True
            return False
    return False


def job_meta(page: Page) -> tuple[str, str]:
    title = page.title() or ""
    host = urlparse(page.url).netloc
    company = ""
    m = re.search(r"(greenhouse\.io|lever\.co|ashbyhq\.com)/(?:embed/job_app\?for=)?([^/?#]+)", page.url)
    if m:
        company = m.group(2)
    role = re.sub(r"\s*[-|@–].*(greenhouse|lever|ashby|careers|jobs).*$", "", title, flags=re.I).strip() or title
    return company or host, role[:100]


def log_row(row: dict):
    new = not LOG_CSV.exists()
    with LOG_CSV.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["date", "company", "role", "url", "resume", "status", "needs_you", "notes"])
        if new:
            w.writeheader()
        w.writerow(row)


def write_report(slug: str, url: str, filler: Filler, extra: str = "") -> Path:
    RUNS.mkdir(exist_ok=True)
    p = RUNS / f"{slug}.md"
    lines = [f"# {slug}", "", url, "", extra, "", "| status | req | question | value | source |", "|---|---|---|---|---|"]
    for r in filler.report:
        lines.append(f"| {r['status']} | {'*' if r['required'] else ''} | {r['label'].replace('|', '/')} | {r['value'].replace('|', '/')} | {r['source']} |")
    q = [r["label"] for r in filler.report if r["status"] in ("NEEDS YOU", "question") and r["kind"] == "textarea"]
    if q:
        lines += ["", "## Questions to answer (paste into an answers file)", ""] + [f"## {x}\n\n" for x in q]
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "job"


# ----------------------------------------------------------------------------
def run_job(page: Page, job: dict, r: str, filler_args) -> tuple[str, str]:
    brain, args = filler_args
    company, role = job_meta(page)
    slug = slugify(f"{company}-{role}")
    filler = Filler(page, brain)

    caps = filler.captcha()
    if not args.dump:
        filler.attach_files()
        filler.check_resume()
        time.sleep(2.5)  # let resume parsers finish before we overwrite
        filler.fill_all()
        filler.mark()
    else:
        filler.fill_all(dump_only=True)
    caps += filler.captcha()

    needs = [x for x in filler.report if x["status"] == "NEEDS YOU"]
    filled = [x for x in filler.report if x["status"] == "filled"]
    status = "dumped" if args.dump else "filled - review"
    notes = ""
    if caps:
        notes = "CAPTCHA/bot check on page: left for you"
    if args.submit and not args.dump:
        if caps or needs:
            notes = notes or f"not submitted: {len(needs)} field(s) need you"
        else:
            ok = submit(page)
            status = "submitted" if ok else "submit clicked - check page"
            caps2 = filler.captcha()
            if caps2:
                status, notes = "blocked by CAPTCHA", "solve it in the tab, then submit"
    rep = write_report(slug, page.url, filler, f"Status: {status}. {notes}")
    print(f"   {company} | {role}")
    print(f"   filled {len(filled)}, needs you {len(needs)}  -> {status} {notes}")
    for x in needs:
        print(f"     - {x['label'][:90]}  ({x['source']})")
    print(f"   report: {rep}")
    if not args.dump:
        log_row({"date": dt.date.today().isoformat(), "company": company, "role": role, "url": page.url,
                 "resume": r, "status": status, "needs_you": len(needs), "notes": notes})
    return (f"{company} | {role}", status)



def load_jobs(arg: str, answers: str | None, resume: str) -> list[dict]:
    if arg.lower().endswith(".csv") and Path(arg).exists():
        with open(arg, newline="", encoding="utf-8-sig") as fh:
            rows = [r for r in csv.DictReader(fh) if (r.get("url") or "").strip() and not r["url"].startswith("#")]
        return [{"url": r["url"].strip(), "answers": (r.get("answers") or "").strip() or None,
                 "resume": (r.get("resume") or resume).strip().lower() or resume} for r in rows]
    return [{"url": arg, "answers": answers, "resume": resume}]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="job URL, or a .csv with columns url,answers,resume")
    ap.add_argument("--answers", help="markdown answers file for this job (## Question / answer)")
    ap.add_argument("--resume", default="mle", help="mle or swe, or a path to a PDF (default mle)")
    ap.add_argument("--submit", action="store_true", default=None, help="click Submit when the page is clean (no CAPTCHA, nothing left for you)")
    ap.add_argument("--no-submit", dest="submit", action="store_false", help="fill only, even if profile.json has auto_submit on")
    ap.add_argument("--parallel", type=int, default=4, help="how many upcoming jobs to load in other tabs at once (default 4)")
    ap.add_argument("--dump", action="store_true", help="only list the form's questions into runs/, fill nothing")
    ap.add_argument("--profile", default=str(HERE / "profile.json"))
    ap.add_argument("--browser-profile", default=str(DEFAULT_PROFILE_DIR), help="Edge profile folder this tool uses (sign-ins are kept)")
    ap.add_argument("--cdp", help="attach to an Edge you started with --remote-debugging-port, e.g. http://localhost:9222")
    ap.add_argument("--browser", default=None, help=argparse.SUPPRESS)  # testing: path to a chromium binary
    ap.add_argument("--headless", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--no-wait", action="store_true", help="exit when done instead of keeping the browser open")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles choke on symbols like ✱
    except Exception:
        pass

    profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
    if args.submit is None:
        args.submit = bool(profile.get("auto_submit", False))
    print("Mode:", "dump questions" if args.dump else ("fill, then submit clean forms" if args.submit else "fill only, you submit"))
    jobs = load_jobs(args.target, args.answers, args.resume)

    with sync_playwright() as pw:
        if args.cdp:
            browser = pw.chromium.connect_over_cdp(args.cdp)
            ctx = browser.contexts[0]
        else:
            kw = dict(headless=args.headless, no_viewport=True, accept_downloads=False)
            if args.browser:
                kw["executable_path"] = args.browser
            else:
                kw["channel"] = "msedge"
            ctx = pw.chromium.launch_persistent_context(args.browser_profile, **kw)

        summary = []
        pages: dict[int, Page] = {}

        def prefetch(k: int):
            # start loading upcoming jobs in their own tabs while we fill the current one
            if k < len(jobs) and k not in pages:
                pg = ctx.new_page()
                pg.set_default_timeout(6000)
                try:
                    pg.goto(application_url(jobs[k]["url"]), wait_until="commit", timeout=20000)
                except PWError:
                    pass
                pages[k] = pg

        for idx, job in enumerate(jobs):
            for k in range(idx, idx + max(1, args.parallel)):
                prefetch(k)
            r = job["resume"]
            resume = profile["resumes"].get(r, r)
            answers_path = Path(job["answers"]) if job["answers"] else None
            if answers_path and not answers_path.is_absolute():
                answers_path = (HERE / answers_path) if (HERE / answers_path).exists() else answers_path
            if answers_path and not answers_path.exists():
                print(f"!! answers file not found: {answers_path}")
                answers_path = None
            brain = Brain(profile, parse_answers(answers_path), resume)

            page = pages[idx]
            print(f"\n=== {job['url']}")
            try:
                open_form(page, job["url"], prefetched=page.url not in ("about:blank", ""))
            except PWError as e:
                print(f"   could not open: {e}")
                summary.append((job["url"], "open failed"))
                continue
            try:
                summary.append(run_job(page, job, r, filler_args=(brain, args)))
            except Exception as e:  # one bad page must not stop the batch
                print(f"   error on this job, left the tab open: {str(e).splitlines()[0][:120]}")
                summary.append((job["url"], "error - check tab"))
                log_row({"date": dt.date.today().isoformat(), "company": "", "role": "", "url": job["url"],
                         "resume": r, "status": "error - check tab", "needs_you": "", "notes": str(e).splitlines()[0][:100]})

        print("\nDone:")
        for s in summary:
            print(f"  {s[1]:<28} {s[0]}")
        if not args.no_wait and not args.headless:
            print("\nTabs stay open for review. Fields outlined red need you. Press Enter here to close the browser.")
            try:
                input()
            except EOFError:
                pass
        if not args.cdp:
            ctx.close()


if __name__ == "__main__":
    sys.exit(main())
