import type { BrowserContext, Page } from "playwright-core";

/**
 * Init script injected ONLY in the demo recording browser context.
 * Renders:
 *  - Smooth animated studio cursor + click ripple rings
 *  - Clean dark lower-third pill (step badge + concise beat caption)
 *  - Branded intro, section-transition, and closing slates
 *  - CSS hiding any dev portals/toasts
 */
export const OVERLAY_INIT_SCRIPT = `
(() => {
  if (window.__raddictationOverlayInstalled) return;
  window.__raddictationOverlayInstalled = true;

  const install = () => {
    if (!document.head || !document.body) return;
    if (document.getElementById("__rd_overlay_style")) return;

    const style = document.createElement("style");
    style.id = "__rd_overlay_style";
    style.textContent = \`
      nextjs-portal,
      [data-nextjs-toast],
      [data-nextjs-dialog-overlay],
      #__next-build-watcher {
        display: none !important;
        visibility: hidden !important;
        opacity: 0 !important;
      }

      #__rd_cursor {
        position: fixed;
        top: 0;
        left: 0;
        width: 24px;
        height: 24px;
        pointer-events: none;
        z-index: 2147483645;
        transform: translate3d(640px, 360px, 0);
        transition: transform 0.36s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.2s ease;
        filter: drop-shadow(0 3px 8px rgba(0,0,0,0.65));
      }

      .__rd_ripple {
        position: fixed;
        width: 14px;
        height: 14px;
        margin-left: -7px;
        margin-top: -7px;
        border-radius: 9999px;
        border: 2.5px solid #38bdf8;
        background: rgba(56, 189, 248, 0.24);
        pointer-events: none;
        z-index: 2147483644;
        animation: __rd_ripple_anim 0.55s ease-out forwards;
      }

      @keyframes __rd_ripple_anim {
        0% { transform: scale(0.6); opacity: 0.95; }
        100% { transform: scale(3.6); opacity: 0; }
      }

      #__rd_lower_third {
        position: fixed;
        left: 50%;
        bottom: 18px;
        transform: translateX(-50%) translateY(16px);
        max-width: 960px;
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 10px 18px;
        border-radius: 9999px;
        background: rgba(2, 6, 23, 0.9);
        border: 1px solid rgba(56, 189, 248, 0.42);
        box-shadow: 0 14px 38px rgba(0, 0, 0, 0.58);
        backdrop-filter: blur(10px);
        color: #f8fafc;
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
        pointer-events: none;
        z-index: 2147483640;
        opacity: 0;
        transition: opacity 0.28s ease, transform 0.28s ease;
      }

      #__rd_lower_third.visible {
        opacity: 1;
        transform: translateX(-50%) translateY(0);
      }

      #__rd_lt_badge {
        display: inline-flex;
        align-items: center;
        padding: 4px 10px;
        border-radius: 9999px;
        background: linear-gradient(135deg, #0284c7, #0ea5e9);
        color: #ffffff;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        white-space: nowrap;
      }

      #__rd_lt_text {
        font-size: 14px;
        font-weight: 500;
        line-height: 1.3;
        color: #e2e8f0;
        white-space: nowrap;
      }

      #__rd_slate {
        position: fixed;
        inset: 0;
        z-index: 2147483646;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        text-align: center;
        padding: 48px;
        background: radial-gradient(circle at 22% 18%, rgba(14, 165, 233, 0.28), transparent 46%),
                    radial-gradient(circle at 80% 82%, rgba(16, 185, 129, 0.18), transparent 45%),
                    linear-gradient(160deg, #020617 0%, #0f172a 55%, #020617 100%);
        color: #f8fafc;
        font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
        opacity: 0;
        pointer-events: none;
        transition: opacity 0.35s ease;
      }

      #__rd_slate.visible {
        opacity: 1;
      }

      #__rd_slate_brand {
        display: inline-flex;
        align-items: center;
        gap: 10px;
        padding: 7px 16px;
        border-radius: 9999px;
        border: 1px solid rgba(56, 189, 248, 0.45);
        background: rgba(14, 165, 233, 0.12);
        color: #7dd3fc;
        font-size: 13px;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin-bottom: 22px;
      }

      #__rd_slate_title {
        font-size: 46px;
        font-weight: 800;
        letter-spacing: -0.025em;
        line-height: 1.12;
        max-width: 960px;
        margin: 0 0 16px 0;
        color: #ffffff;
      }

      #__rd_slate_sub {
        font-size: 19px;
        font-weight: 400;
        line-height: 1.5;
        max-width: 780px;
        margin: 0;
        color: #cbd5e1;
      }

      #__rd_slate_footer {
        margin-top: 34px;
        font-size: 13px;
        font-weight: 600;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #64748b;
      }
    \`;
    document.head.appendChild(style);

    const cursor = document.createElement("div");
    cursor.id = "__rd_cursor";
    cursor.innerHTML = \`
      <svg viewBox="0 0 24 24" width="24" height="24" fill="none">
        <path d="M4 2.5L19.5 12.2L12.6 13.7L9.5 20.5L4 2.5Z" fill="#ffffff" stroke="#020617" stroke-width="1.8" stroke-linejoin="round"/>
      </svg>
    \`;
    document.body.appendChild(cursor);

    const lt = document.createElement("div");
    lt.id = "__rd_lower_third";
    lt.innerHTML = '<span id="__rd_lt_badge"></span><span id="__rd_lt_text"></span>';
    document.body.appendChild(lt);

    const slate = document.createElement("div");
    slate.id = "__rd_slate";
    slate.innerHTML = \`
      <div id="__rd_slate_brand">RadDictation by RadManagement LLC</div>
      <h1 id="__rd_slate_title"></h1>
      <p id="__rd_slate_sub"></p>
      <div id="__rd_slate_footer">Strictly Non-SaMD Clinical Dictation &amp; Workflow Platform · Synthetic Demo Data</div>
    \`;
    document.body.appendChild(slate);
  };

  window.__rdOverlay = {
    ensure: install,
    moveCursor: (x, y) => {
      install();
      const el = document.getElementById("__rd_cursor");
      if (el) el.style.transform = \`translate3d(\${Math.round(x)}px, \${Math.round(y)}px, 0)\`;
    },
    ripple: (x, y) => {
      install();
      const r = document.createElement("div");
      r.className = "__rd_ripple";
      r.style.left = \`\${Math.round(x)}px\`;
      r.style.top = \`\${Math.round(y)}px\`;
      document.body.appendChild(r);
      setTimeout(() => r.remove(), 600);
    },
    setCaption: (badge, text) => {
      install();
      const lt = document.getElementById("__rd_lower_third");
      const b = document.getElementById("__rd_lt_badge");
      const t = document.getElementById("__rd_lt_text");
      if (b) b.textContent = badge;
      if (t) t.textContent = text;
      if (lt) lt.classList.add("visible");
    },
    clearCaption: () => {
      const lt = document.getElementById("__rd_lower_third");
      if (lt) lt.classList.remove("visible");
    },
    showSlate: (eyebrow, title, subtitle) => {
      install();
      const slate = document.getElementById("__rd_slate");
      const b = document.getElementById("__rd_slate_brand");
      const t = document.getElementById("__rd_slate_title");
      const s = document.getElementById("__rd_slate_sub");
      if (b) b.textContent = eyebrow;
      if (t) t.textContent = title;
      if (s) s.textContent = subtitle;
      if (slate) slate.classList.add("visible");
    },
    hideSlate: () => {
      const slate = document.getElementById("__rd_slate");
      if (slate) slate.classList.remove("visible");
    },
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", install);
  } else {
    install();
  }
})();
`;

export async function attachStudioOverlay(context: BrowserContext): Promise<void> {
  await context.addInitScript(OVERLAY_INIT_SCRIPT);
}

export async function ensureOverlay(page: Page): Promise<void> {
  await page.evaluate(() => {
    const ov = (window as unknown as { __rdOverlay?: { ensure: () => void } }).__rdOverlay;
    ov?.ensure();
  });
}

export async function setCaption(page: Page, badge: string, text: string): Promise<void> {
  await page.evaluate(
    ([b, t]) => {
      const ov = (window as unknown as { __rdOverlay?: { setCaption: (a: string, b: string) => void } }).__rdOverlay;
      ov?.setCaption(b, t);
    },
    [badge, text]
  );
}

export async function clearCaption(page: Page): Promise<void> {
  await page.evaluate(() => {
    const ov = (window as unknown as { __rdOverlay?: { clearCaption: () => void } }).__rdOverlay;
    ov?.clearCaption();
  });
}

export async function showSlate(page: Page, eyebrow: string, title: string, subtitle: string): Promise<void> {
  await page.evaluate(
    ([e, t, s]) => {
      const ov = (
        window as unknown as { __rdOverlay?: { showSlate: (a: string, b: string, c: string) => void } }
      ).__rdOverlay;
      ov?.showSlate(e, t, s);
    },
    [eyebrow, title, subtitle]
  );
}

export async function hideSlate(page: Page): Promise<void> {
  await page.evaluate(() => {
    const ov = (window as unknown as { __rdOverlay?: { hideSlate: () => void } }).__rdOverlay;
    ov?.hideSlate();
  });
}

export async function smoothMoveTo(page: Page, selector: string): Promise<{ x: number; y: number }> {
  const loc = page.locator(selector).first();
  await loc.scrollIntoViewIfNeeded();
  const box = await loc.boundingBox();
  if (!box) {
    throw new Error(`Element not visible for smoothMoveTo: ${selector}`);
  }
  const x = box.x + box.width / 2;
  const y = box.y + box.height / 2;
  await page.evaluate(
    ([px, py]) => {
      const ov = (window as unknown as { __rdOverlay?: { moveCursor: (a: number, b: number) => void } }).__rdOverlay;
      ov?.moveCursor(px, py);
    },
    [x, y]
  );
  await page.waitForTimeout(380);
  return { x, y };
}

export async function smoothClick(page: Page, selector: string): Promise<void> {
  const { x, y } = await smoothMoveTo(page, selector);
  await page.evaluate(
    ([px, py]) => {
      const ov = (window as unknown as { __rdOverlay?: { ripple: (a: number, b: number) => void } }).__rdOverlay;
      ov?.ripple(px, py);
    },
    [x, y]
  );
  await page.locator(selector).first().click();
  await page.waitForTimeout(260);
}

export async function smoothFill(
  page: Page,
  selector: string,
  value: string,
  opts?: { instant?: boolean }
): Promise<void> {
  await smoothClick(page, selector);
  const loc = page.locator(selector).first();
  const inputType = await loc.getAttribute("type");
  if (opts?.instant || inputType === "date") {
    await loc.fill(value);
  } else {
    await loc.fill("");
    await loc.pressSequentially(value, { delay: 24 });
  }
  await page.waitForTimeout(180);
}

export async function smoothScrollTo(page: Page, selector: string): Promise<void> {
  await page.locator(selector).first().scrollIntoViewIfNeeded();
  await page.waitForTimeout(320);
}
