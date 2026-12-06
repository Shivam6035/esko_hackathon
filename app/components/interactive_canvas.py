from __future__ import annotations

import base64
import json
from io import BytesIO
from typing import Any
from PIL import Image
import streamlit.components.v1 as components


def render_interactive_artwork_canvas(
    page_image: Image.Image,
    elements: list[dict[str, Any]],
    height: int = 580,
) -> None:
    """
    Render a zoom/pan-enabled artwork inspector with normalized bounding boxes.
    Each item in `elements` expects:
      id, label, category, panel, exact_text, status ('conflict'|'regulatory'|'proposed'|'approved'|'protected'),
      bbox: {'x0': float, 'y0': float, 'x1': float, 'y1': float} (0..1 normalized).
    """
    buf = BytesIO()
    page_image.save(buf, format="PNG")
    img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    payload = json.dumps(elements)

    html_doc = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <style>
      body {{ margin:0; background:#09090B; color:#FAFAFA; font-family:Inter,system-ui,sans-serif; overflow:hidden; }}
      .toolbar {{ display:flex; align-items:center; justify-content:space-between; padding:8px 12px; background:#111113; border-bottom:1px solid #27272A; font-size:12px; }}
      .btn {{ background:#18181B; color:#FAFAFA; border:1px solid #27272A; border-radius:6px; padding:4px 10px; cursor:pointer; margin-right:6px; }}
      .btn:hover {{ border-color:#52525B; }}
      .legend {{ display:flex; gap:10px; flex-wrap:wrap; align-items:center; }}
      .dot {{ width:9px; height:9px; border-radius:50%; display:inline-block; margin-right:4px; }}
      .workspace {{ display:grid; grid-template-columns: 1fr 290px; height: calc(100vh - 44px); }}
      .viewport {{ position:relative; overflow:hidden; background:#09090B; cursor:grab; display:flex; align-items:center; justify-content:center; }}
      .viewport:active {{ cursor:grabbing; }}
      .stage {{ position:relative; transform-origin:center center; transition:transform 80ms linear; }}
      .stage img {{ display:block; max-width:100%; max-height:calc(100vh - 70px); user-select:none; pointer-events:none; }}
      .bbox {{ position:absolute; border:2px solid; border-radius:3px; cursor:pointer; box-sizing:border-box; transition:background 120ms ease; }}
      .inspector {{ background:#111113; border-left:1px solid #27272A; padding:14px; overflow-y:auto; font-size:13px; }}
      .k {{ color:#71717A; font-size:11px; text-transform:uppercase; letter-spacing:0.05em; margin-top:12px; }}
      .v {{ color:#FAFAFA; margin-top:4px; word-break:break-word; }}
      .mono {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; }}
    </style>
    </head>
    <body>
      <div class="toolbar">
        <div>
          <button class="btn" onclick="zoom(0.2)">Zoom +</button>
          <button class="btn" onclick="zoom(-0.2)">Zoom −</button>
          <button class="btn" onclick="resetView()">Fit / Reset</button>
        </div>
        <div class="legend">
          <span><span class="dot" style="background:#EF4444"></span>Conflict</span>
          <span><span class="dot" style="background:#F59E0B"></span>Regulatory</span>
          <span><span class="dot" style="background:#8B5CF6"></span>Proposed</span>
          <span><span class="dot" style="background:#22C55E"></span>Approved</span>
          <span><span class="dot" style="background:#71717A"></span>Protected</span>
        </div>
      </div>
      <div class="workspace">
        <div class="viewport" id="viewport">
          <div class="stage" id="stage">
            <img id="artImg" src="data:image/png;base64,{img_b64}" alt="Packaging artwork preview" />
          </div>
        </div>
        <div class="inspector" id="inspector">
          <div style="font-weight:600; font-size:14px;">Element Inspector</div>
          <div style="color:#A1A1AA; margin-top:6px;">Click any bounding box on the artwork to inspect extracted text, panel location, and status.</div>
        </div>
      </div>
      <script>
        const ELEMENTS = {payload};
        const COLORS = {{
          conflict:   ['#EF4444', 'rgba(239,68,68,0.16)'],
          regulatory: ['#F59E0B', 'rgba(245,158,11,0.16)'],
          proposed:   ['#8B5CF6', 'rgba(139,92,246,0.16)'],
          approved:   ['#22C55E', 'rgba(34,197,94,0.16)'],
          protected:  ['#71717A', 'rgba(113,113,122,0.10)']
        }};
        let scale = 1, tx = 0, ty = 0, dragging = false, sx = 0, sy = 0;
        const stage = document.getElementById('stage');
        const vp = document.getElementById('viewport');
        const insp = document.getElementById('inspector');

        function applyTransform() {{
          stage.style.transform = `translate(${{tx}}px, ${{ty}}px) scale(${{scale}})`;
        }}
        function zoom(delta) {{
          scale = Math.min(4, Math.max(0.5, scale + delta));
          applyTransform();
        }}
        function resetView() {{ scale = 1; tx = 0; ty = 0; applyTransform(); }}

        vp.addEventListener('mousedown', e => {{
          if (e.target.classList.contains('bbox')) return;
          dragging = true; sx = e.clientX - tx; sy = e.clientY - ty;
        }});
        window.addEventListener('mousemove', e => {{
          if (!dragging) return;
          tx = e.clientX - sx; ty = e.clientY - sy; applyTransform();
        }});
        window.addEventListener('mouseup', () => dragging = false);

        function escapeHtml(s) {{
          return String(s ?? '').replace(/[&<>"']/g, m => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[m]));
        }}

        function selectElement(el) {{
          const [stroke] = COLORS[el.status] || COLORS.protected;
          insp.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <span class="mono" style="color:${{stroke}}; font-weight:600;">${{escapeHtml(el.status).toUpperCase()}}</span>
              <span class="mono" style="color:#71717A;">${{escapeHtml(el.id)}}</span>
            </div>
            <div class="k">Category / Panel</div>
            <div class="v">${{escapeHtml(el.category)}} · ${{escapeHtml(el.panel)}}</div>
            <div class="k">Location</div>
            <div class="v">${{escapeHtml(el.location_label || 'Detected region')}}</div>
            <div class="k">Extracted Text</div>
            <div class="v mono" style="background:#18181B; padding:8px; border-radius:6px; border:1px solid #27272A;">${{escapeHtml(el.exact_text)}}</div>
          `;
        }}

        ELEMENTS.forEach(el => {{
          if (!el.bbox) return;
          const [stroke, fill] = COLORS[el.status] || COLORS.protected;
          const div = document.createElement('div');
          div.className = 'bbox';
          div.style.left = (el.bbox.x0 * 100) + '%';
          div.style.top = (el.bbox.y0 * 100) + '%';
          div.style.width = ((el.bbox.x1 - el.bbox.x0) * 100) + '%';
          div.style.height = ((el.bbox.y1 - el.bbox.y0) * 100) + '%';
          div.style.borderColor = stroke;
          div.style.background = fill;
          div.title = `${{el.category}}: ${{el.exact_text}}`;
          div.onclick = (e) => {{ e.stopPropagation(); selectElement(el); }};
          stage.appendChild(div);
        }});
      </script>
    </body>
    </html>
    """
    components.html(html_doc, height=height, scrolling=False)