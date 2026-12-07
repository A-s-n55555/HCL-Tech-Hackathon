// AI-A page (owner M2). Sends the need to POST /api/ai/assistant/ and renders the JSON.
// Every value from the server goes in with textContent, so model text can never become HTML.
(function () {
  // M1's phApi throws PhApiError on non-2xx; this keeps the {ok, status, data} shape used below.
  async function post(url, body) {
    try {
      return { ok: true, status: 200, data: await window.phApi.post(url, body) };
    } catch (e) {
      if (!(e instanceof window.PhApiError)) throw e;
      return { ok: false, status: e.status, data: { error: { code: e.code, message: e.message, fields: e.fields } } };
    }
  }
  const $ = (id) => document.getElementById(id);
  const form = $("assistant-form");
  if (!form) return;
  const message = $("message");
  let last = null;
  let newConversation = false;

  const inr = (n) => {
    const neg = n < 0;
    const [whole, frac] = Math.abs(Number(n)).toFixed(2).split(".");
    const head = whole.slice(0, -3), tail = whole.slice(-3);
    const grouped = head ? head.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + tail : tail;
    return (neg ? "-" : "") + "INR " + (frac === "00" ? grouped : grouped + "." + frac);
  };
  const day = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  const show = (el, on) => el.classList.toggle("d-none", !on);

  function busy(on) {
    show($("spinner"), on);
    $("ask-button").disabled = on;
    $("ask-label").textContent = on ? "Thinking..." : "Find contract items";
  }

  function stockBadge(availability) {
    const span = document.createElement("span");
    const map = { IN_STOCK: ["success", "In stock"], LOW_STOCK: ["warning", "Low stock"], OUT_OF_STOCK: ["secondary", "Out of stock"] };
    const [tone, label] = map[availability] || ["secondary", availability];
    span.className = "badge text-bg-" + tone;
    span.textContent = label;
    return span;
  }

  function card(r) {
    const node = $("reco-card").content.cloneNode(true);
    node.querySelector(".js-sku").textContent = r.sku;
    node.querySelector(".js-stock").appendChild(stockBadge(r.availability));
    node.querySelector(".js-name").textContent = r.productName;
    node.querySelector(".js-reason").textContent = r.reason;
    node.querySelector(".js-qty").textContent = r.quantity;
    node.querySelector(".js-unit").textContent = inr(r.unitPrice);
    node.querySelector(".js-total").textContent = inr(r.lineTotal);
    let delivery = r.laterDate
      ? `${r.availableNow} ship now, ${r.quantity - r.availableNow} on ${day(r.laterDate)}`
      : `All ${r.quantity} ship in ${r.leadTimeDays} days`;
    if (r.flags.includes("LATE_FOR_DEADLINE")) delivery += " (may be late for your date)";
    node.querySelector(".js-delivery").textContent = delivery;
    return node;
  }

  function render(data) {
    last = data;
    show($("result"), true);
    show($("fallback"), data.meta.fallback);
    if (data.meta.fallback) {
      $("fallback").querySelector(".js-text").textContent = data.message;
      $("fallback").querySelector(".js-link").href = data.searchUrl || "/catalogue/";
    }
    show($("clarify"), !!data.clarifyingQuestion);
    $("clarify").querySelector(".js-text").textContent = data.clarifyingQuestion || "";
    $("interpreted").textContent = data.interpretedRequirement;
    $("summary").textContent = data.meta.fallback ? "" : data.message || "";

    const cards = $("cards");
    cards.replaceChildren(...data.recommendations.map(card));

    const list = $("unmatched").querySelector("ul");
    list.replaceChildren(...data.unmatched.map((u) => {
      const li = document.createElement("li");
      li.textContent = u.closestSku
        ? `${u.request}: closest is ${u.closestProductName} (${u.closestSku}) at ${inr(u.closestUnitPrice)}, ${inr(u.overBy)} over your limit.`
        : `${u.request}: ${u.note}`;
      return li;
    }));
    show($("unmatched"), data.unmatched.length > 0);

    const hasRecos = data.recommendations.length > 0;
    show($("totals"), hasRecos);
    if (hasRecos) {
      $("subtotal").textContent = inr(data.orderSubtotal);
      $("budget-label").textContent = data.budgetSource === "COST_CENTER" ? "Cost center budget left" : "Your budget";
      $("budget").textContent = data.budget === null ? "-" : inr(data.budget);
      const head = $("headroom");
      if (data.withinBudget === null) { head.textContent = ""; }
      else {
        head.className = "badge fs-6 " + (data.withinBudget ? "text-bg-success" : "text-bg-danger");
        head.textContent = data.withinBudget ? `Within budget by ${inr(data.budgetHeadroom)}` : `Over budget by ${inr(-data.budgetHeadroom)}`;
      }
    }
    if (data.clarifyingQuestion) { message.value = ""; message.focus(); }
  }

  async function ask(text) {
    const err = $("form-error");
    show(err, false);
    if (!text.trim()) { err.textContent = "Describe what you need."; show(err, true); return; }
    busy(true);
    const res = await post("/api/ai/assistant/", {
      message: text, costCenterId: $("cost-center").value || null, newConversation,
    });
    busy(false);
    newConversation = false;
    if (res.ok) { render(res.data); return; }
    const e = (res.data && res.data.error) || {};
    err.textContent = (e.fields && Object.values(e.fields)[0]) || e.message || "Something went wrong. Try again.";
    show(err, true);
  }

  form.addEventListener("submit", (e) => { e.preventDefault(); ask(message.value); });
  document.querySelectorAll(".js-example").forEach((b) => b.addEventListener("click", () => {
    message.value = b.dataset.text; newConversation = true; message.focus();
  }));
  $("new-request").addEventListener("click", () => {
    newConversation = true; message.value = ""; show($("result"), false); message.focus();
  });

  $("add-to-cart").addEventListener("click", async () => {
    if (!last) return;
    for (const r of last.recommendations) {
      const res = await post("/api/catalog/cart/items/", { sku: r.sku, quantity: r.quantity });
      if (!res.ok) { $("form-error").textContent = "Could not add " + r.sku + " to the cart."; show($("form-error"), true); return; }
    }
    window.location.href = "/catalogue/cart/";
  });

  const toReq = $("add-to-requisition");
  if (toReq) toReq.addEventListener("click", async () => {
    const res = await post("/api/ai/assistant/add-to-requisition/", { interactionId: last && last.interactionId });
    if (res.ok) { window.location.href = res.data.url; return; }
    $("form-error").textContent = (res.data && res.data.error && res.data.error.message) || "Could not create the requisition.";
    show($("form-error"), true);
  });
})();
