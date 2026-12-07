// Cart page (owner M2): quantity changes go to POST /api/catalog/cart/items/ and the page shows the
// re-priced cart the server returns. The browser never computes a price.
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
  const table = document.getElementById("cart-table");
  if (!table) return;
  const errorBox = document.getElementById("cart-error");
  const inr = (n) => {
    const [whole, frac] = Number(n).toFixed(2).split(".");
    const head = whole.slice(0, -3), tail = whole.slice(-3);
    const grouped = head ? head.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + tail : tail;
    return frac === "00" ? grouped : grouped + "." + frac;
  };
  const fmtDate = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });

  function render(cart) {
    const bySku = Object.fromEntries(cart.lines.map((l) => [l.sku, l]));
    table.querySelectorAll("tbody tr").forEach((row) => {
      const line = bySku[row.dataset.sku];
      if (!line) { row.remove(); return; }
      row.querySelector(".js-unit").textContent = inr(line.unitPrice);
      row.querySelector(".js-line").textContent = inr(line.lineTotal);
      row.querySelector(".js-delivery").innerHTML = line.qtyLater
        ? `<span class="badge text-bg-warning">Split</span> ${line.qtyNow} now, ${line.qtyLater} on ${fmtDate(line.laterDate)}`
        : "All now";
    });
    document.getElementById("cart-subtotal").textContent = inr(cart.subtotal);
    document.getElementById("cart-gst").textContent = inr(cart.gst);
    document.getElementById("cart-total").textContent = inr(cart.total);
    document.getElementById("cart-savings").textContent = inr(cart.savings);
    if (!cart.lines.length) window.location.reload();
  }

  async function setQty(sku, quantity) {
    const res = await post("/api/catalog/cart/items/", { sku, quantity });
    if (res.ok) { errorBox.classList.add("d-none"); render(res.data); return; }
    const err = (res.data && res.data.error) || {};
    errorBox.textContent = (err.fields && Object.values(err.fields)[0]) || err.message || "Could not update the cart.";
    errorBox.classList.remove("d-none");
  }

  table.addEventListener("change", (e) => {
    if (!e.target.classList.contains("js-qty")) return;
    setQty(e.target.closest("tr").dataset.sku, e.target.value === "" ? -1 : Number(e.target.value));
  });
  table.addEventListener("click", (e) => {
    const btn = e.target.closest(".js-remove");
    if (btn) setQty(btn.closest("tr").dataset.sku, 0);
  });
})();
