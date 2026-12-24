const form = document.querySelector("#search-form");
const input = document.querySelector("#query");
const button = document.querySelector("#search-button");
const statusMessage = document.querySelector("#status");
const resultsArea = document.querySelector("#results-area");
const sourceInputs = [...document.querySelectorAll('input[name="source"]')];

function escapeHTML(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

function safeURL(value) {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) ? url.href : "";
  } catch {
    return "";
  }
}

function updateProviderStatus(providers) {
  for (const [provider, inputValue] of [["web", "web"], ["youtube", "youtube"]]) {
    const chip = document.querySelector(`#${inputValue}-chip`);
    const checkbox = chip.querySelector("input");
    const label = chip.querySelector(".source-status");
    const available = Boolean(providers[provider]);
    label.textContent = available ? "متصل" : "نیازمند API";
    label.classList.toggle("ready-tag", available);
    checkbox.disabled = !available;
    if (!available) checkbox.checked = false;
  }
}

function renderWelcome() {
  resultsArea.innerHTML = `
    <section class="welcome-grid">
      <article class="welcome-card welcome-main">
        <div class="welcome-icon">✳</div><h2>ایدهٔ بهتر، با شنیدن صدای واقعی وب</h2>
        <p>یک جست‌وجو، چند منبع، و بینش‌هایی که به ایدهٔ محتوایی قابل‌اجرا تبدیل می‌شوند.</p>
        <div class="welcome-steps"><span><b>۱</b> موضوعت را وارد کن</span><i>→</i><span><b>۲</b> شواهد را بررسی کن</span><i>→</i><span><b>۳</b> ایده بساز</span></div>
      </article>
      <article class="welcome-card trust-card"><div class="trust-icon">◉</div><strong>شفاف، نه جادویی</strong>
        <p>هر یافته به منبعش لینک دارد. تحلیل احساسات تقریبی است و هیچ نتیجه‌ای را به‌عنوان نظر همهٔ کاربران جا نمی‌زنیم.</p>
        <a href="#sources">دربارهٔ منابع و تحلیل <span>←</span></a></article>
    </section>`;
}

function renderResult(result) {
  const href = safeURL(result.url);
  const comments = Array.isArray(result.comments) ? result.comments : [];
  return `<article class="result-card">
    <div class="result-meta"><span class="result-source"><i></i>${escapeHTML(result.source)}</span>
      ${result.kind === "comment" ? '<span class="comment-label">نظر عمومی</span>' : ""}
    </div>
    <h3>${href ? `<a href="${escapeHTML(href)}" target="_blank" rel="noopener noreferrer">${escapeHTML(result.title)}</a>` : escapeHTML(result.title)}</h3>
    <p>${escapeHTML(result.snippet || "این منبع توضیح کوتاهی ارائه نکرده است.")}</p>
    ${comments.length ? `<div class="comment-count">◌ ${comments.length} نظر عمومی دریافت شد</div>` : ""}
    ${href ? `<a class="source-link" href="${escapeHTML(href)}" target="_blank" rel="noopener noreferrer">مشاهدهٔ منبع <span>↗</span></a>` : ""}
  </article>`;
}

function renderInsights(insights) {
  const sentiment = insights.commentSentiment || {};
  const sentimentLabel = (key) => ({ positive: "مثبت", neutral: "خنثی", negative: "منفی" })[key] || key;
  const sentimentRows = ["positive", "neutral", "negative"].map((key) =>
    `<span class="sentiment-item"><i class="sentiment-${key}"></i>${sentimentLabel(key)} <b>${Number(sentiment[key] || 0)}</b></span>`
  ).join("");
  const ideas = (insights.ideas || []).map((idea, index) =>
    `<li><span class="idea-number">۰${index + 1}</span><p>${escapeHTML(idea)}</p><button class="copy-idea" type="button" data-copy="${escapeHTML(idea)}" aria-label="کپی ایده">▢</button></li>`
  ).join("");
  const themes = (insights.themes || []).length
    ? insights.themes.map((theme) => `<span class="theme-chip">${escapeHTML(theme.term)} <b>${Number(theme.count)}</b></span>`).join("")
    : '<span class="muted-copy">هنوز موضوع پرتکراری دیده نشد.</span>';
  return `<section class="insights-section" id="insights">
    <div class="section-heading"><div><span class="section-kicker">خلاصهٔ پژوهش</span><h2>چه چیزی پیدا کردیم؟</h2></div><span class="result-total">${Number(insights.resultCount)} منبع</span></div>
    <div class="insight-grid">
      <article class="insight-card reaction-card"><div class="card-heading"><span class="card-icon">◉</span><div><h3>بازتاب نظرها</h3><p>${Number(insights.commentCount)} نظر عمومی بررسی شد</p></div></div>
        <div class="sentiment-list">${sentimentRows}</div><p class="notice">${escapeHTML(insights.notice)}</p></article>
      <article class="insight-card theme-card"><div class="card-heading"><span class="card-icon">⌘</span><div><h3>موضوعات پرتکرار</h3><p>واژه‌های برجسته در نتایج</p></div></div><div class="theme-list">${themes}</div>
        <p class="notice">این شمارش از متن نتایج است؛ به‌تنهایی نشانهٔ محبوبیت یا نظر عمومی نیست.</p></article>
    </div>
    <article class="idea-card"><div class="idea-heading"><div><span class="section-kicker">از پژوهش تا اجرا</span><h3>سه مسیر برای محتوای بعدی</h3></div><span class="idea-spark">✦</span></div>
      <ul class="idea-list">${ideas}</ul>
      <div class="draft-review"><div><span class="review-good">✦ نسخهٔ قوی‌تر</span><p>${escapeHTML(insights.draftReview.strong)}</p></div>
        <div><span class="review-risk">△ نسخهٔ ضعیف‌تر / پرریسک</span><p>${escapeHTML(insights.draftReview.risk)}</p></div></div>
    </article>
  </section>`;
}

function renderResponse(data) {
  const results = Array.isArray(data.results) ? data.results : [];
  const warnings = Array.isArray(data.warnings) ? data.warnings : [];
  const resultMarkup = results.length
    ? results.map(renderResult).join("")
    : '<div class="empty-results"><span>⌕</span><h3>منبعی پیدا نشد</h3><p>عبارت دیگری امتحان کن یا منبع‌های متصل را بررسی کن.</p></div>';
  resultsArea.innerHTML = `
    ${warnings.length ? `<div class="warning-banner"><b>!</b><div>${warnings.map(escapeHTML).join("<br>")}</div></div>` : ""}
    ${renderInsights(data.insights)}
    <section class="sources-section" id="sources"><div class="section-heading"><div><span class="section-kicker">شواهد قابل‌پیگیری</span><h2>منابع پیدا‌شده</h2></div>
      <span class="result-total">${results.length} نتیجه${data.cached ? " · از حافظهٔ موقت" : ""}</span></div>
      <div class="source-results">${resultMarkup}</div>
    </section>`;
  resultsArea.querySelectorAll(".copy-idea").forEach((copyButton) => {
    copyButton.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(copyButton.dataset.copy);
        copyButton.textContent = "✓";
        setTimeout(() => { copyButton.textContent = "▢"; }, 1200);
      } catch {
        statusMessage.textContent = "کپی خودکار پشتیبانی نشد؛ متن ایده را دستی انتخاب کنید.";
      }
    });
  });
}

async function loadProviders() {
  try {
    const response = await fetch("/api/config", { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("config unavailable");
    const data = await response.json();
    updateProviderStatus(data.providers || {});
  } catch {
    statusMessage.textContent = "وضعیت اتصال منابع دریافت نشد؛ ویکی‌پدیا همچنان قابل جست‌وجو است.";
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = input.value.trim();
  const sources = sourceInputs.filter((source) => source.checked).map((source) => source.value);
  if (!query) {
    input.focus();
    statusMessage.textContent = "برای شروع، یک موضوع بنویس.";
    return;
  }
  if (!sources.length) {
    statusMessage.textContent = "حداقل یک منبع جست‌وجو انتخاب کن.";
    return;
  }
  button.disabled = true;
  button.innerHTML = '<span class="loading-mark">✳</span> در حال جست‌وجو';
  statusMessage.textContent = "در حال دریافت اطلاعات عمومی از منابع انتخاب‌شده…";
  resultsArea.innerHTML = '<div class="loading-card"><span class="spinner"></span><strong>داریم موضوعت را می‌گردیم</strong><p>ممکن است چند لحظه طول بکشد.</p></div>';
  try {
    const params = new URLSearchParams({ q: query, source: sources.join(",") });
    const response = await fetch(`/api/search?${params}`, { headers: { Accept: "application/json" } });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "جست‌وجو انجام نشد.");
    renderResponse(data);
    statusMessage.textContent = `پژوهش «${query}» آماده است. هر یافته را پیش از استفاده در منبع اصلی بررسی کن.`;
  } catch (error) {
    resultsArea.innerHTML = "";
    statusMessage.textContent = error.message || "اتصال به منبع برقرار نشد؛ دوباره تلاش کن.";
  } finally {
    button.disabled = false;
    button.innerHTML = "<span>✦</span> شروع پژوهش";
  }
});

document.querySelector(".help-button").addEventListener("click", () => {
  statusMessage.textContent = "روند فقط محتوای عمومی را جست‌وجو می‌کند؛ کلید API را در سمت سرور تنظیم کنید. تحلیل احساسات تقریبی است.";
});

loadProviders();
