// TiffinLoop website. Each section appears as soon as the API supports it.
const $ = (id) => document.getElementById(id);

const STATUS_TEXT = {
  placed: "Placed. Waiting for payment.",
  paid: "Paid. The kitchen has your order.",
  cooking: "Cooking now.",
  out_for_delivery: "On the way to your office.",
  delivered: "Delivered. Enjoy your lunch!",
  box_returned: "Box collected. Thank you!",
};

async function api(path, options = {}) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.error || `Request failed (${response.status})`);
  }
  return body;
}

function show(id, text, isError = false) {
  const element = $(id);
  element.textContent = text;
  element.classList.toggle("error", isError);
}

function formJson(form) {
  return Object.fromEntries(new FormData(form).entries());
}

function remember(orderId) {
  $("pay-order-id").value = orderId;
  $("track-order-id").value = orderId;
  try {
    localStorage.setItem("tiffinloop-last-order", orderId);
  } catch (error) {
    // Private browsing can block storage; the forms still work.
  }
}

function lastOrder() {
  try {
    return localStorage.getItem("tiffinloop-last-order") || "";
  } catch (error) {
    return "";
  }
}

async function loadMenu(features) {
  const menu = await api("/api/menu");
  let photos = {};
  if (features.includes("photos")) {
    photos = await api("/api/photos").catch(() => ({}));
  }
  show("menu-status", `Menu for ${menu.date}.`);
  $("menu").innerHTML = "";
  for (const select of [$("dish-select"), $("review-dish")]) {
    select.innerHTML = "";
  }
  for (const dish of menu.dishes) {
    const card = document.createElement("article");
    card.className = "card";
    if (photos[dish.id]) {
      const image = document.createElement("img");
      image.src = photos[dish.id];
      image.alt = dish.name;
      card.append(image);
    }
    const title = document.createElement("h3");
    title.textContent = dish.name;
    const details = document.createElement("p");
    details.textContent = `₹${dish.price} · cooked by ${dish.chef}`;
    card.append(title, details);
    $("menu").append(card);
    for (const select of [$("dish-select"), $("review-dish")]) {
      const option = document.createElement("option");
      option.value = dish.id;
      option.textContent = `${dish.name} (₹${dish.price})`;
      select.append(option);
    }
  }
}

async function loadReviews() {
  const reviews = await api("/api/reviews");
  const list = $("reviews");
  list.innerHTML = "";
  if (reviews.length === 0) {
    list.textContent = "No reviews yet. Be the first!";
    return;
  }
  for (const review of reviews) {
    const item = document.createElement("div");
    item.className = "review";
    const heading = document.createElement("strong");
    heading.textContent = `${"★".repeat(review.rating)} ${review.dish_id}`;
    const text = document.createElement("p");
    text.textContent = `${review.comment} — ${review.name}`;
    item.append(heading, text);
    list.append(item);
  }
}

$("order-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  show("order-result", "Placing your order…");
  try {
    const data = formJson(event.target);
    data.quantity = Number(data.quantity);
    const order = await api("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    remember(order.id);
    show("order-result", `Order placed: ${order.quantity} × ${order.dish}, ₹${order.amount}. Order ID ${order.id}`);
  } catch (error) {
    show("order-result", error.message, true);
  }
});

$("pay-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  show("pay-result", "Paying…");
  try {
    const data = formJson(event.target);
    const result = await api(`/api/orders/${encodeURIComponent(data.order_id)}/pay`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ upi_id: data.upi_id }),
    });
    show("pay-result", `Paid. Payment reference ${result.payment_ref}.`);
  } catch (error) {
    show("pay-result", error.message, true);
  }
});

$("track-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = formJson(event.target);
    const order = await api(`/api/orders/${encodeURIComponent(data.order_id)}`);
    show("track-result", STATUS_TEXT[order.status] || order.status);
  } catch (error) {
    show("track-result", error.message, true);
  }
});

$("review-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const data = formJson(event.target);
    data.rating = Number(data.rating);
    await api("/api/reviews", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    });
    show("review-result", "Thanks for your review!");
    event.target.reset();
    await loadReviews();
  } catch (error) {
    show("review-result", error.message, true);
  }
});

async function start() {
  let health;
  try {
    health = await api("/api/health");
  } catch (error) {
    show("menu-status", "The API is not answering right now.", true);
    return;
  }
  const features = health.features || [];
  $("footer").textContent = `TiffinLoop · ${health.env} · revision ${health.revision}`;
  $("order-section").hidden = !features.includes("orders");
  $("track-section").hidden = !features.includes("orders");
  $("pay-section").hidden = !features.includes("payments");
  $("reviews-section").hidden = !features.includes("reviews");
  const previous = lastOrder();
  if (previous) {
    remember(previous);
  }
  if (features.includes("menu")) {
    await loadMenu(features).catch((error) => show("menu-status", error.message, true));
  }
  if (features.includes("reviews")) {
    await loadReviews().catch(() => {});
  }
}

start();
