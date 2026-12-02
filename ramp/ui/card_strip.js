// Horizontal, scrollable strip of card images (Similar cards).
// Clicking a card sends its id back to Python as the "open" trigger.
// Card names come from Scryfall data and are inserted with textContent only.

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}

export default function (component) {
  const { data, setTriggerValue, parentElement } = component;
  let root = parentElement.querySelector(".strip-root");
  if (!root) {
    root = el("div", "strip-root");
    parentElement.appendChild(root);
  }

  const track = el("div", "track");
  for (const item of data.items || []) {
    const tile = el("button", "tile");
    tile.type = "button";
    tile.title = item.name;
    if (item.image) {
      const img = el("img");
      img.src = item.image;
      img.alt = item.name;
      img.loading = "lazy";
      tile.appendChild(img);
    } else {
      tile.appendChild(el("div", "noimg", item.name));
    }
    tile.appendChild(el("div", "name", item.name));
    tile.appendChild(el("div", "score", item.score));
    tile.addEventListener("click", () => setTriggerValue("open", item.id));
    track.appendChild(tile);
  }

  const left = el("button", "arrow left", "‹");
  const right = el("button", "arrow right", "›");
  left.type = right.type = "button";
  left.title = "Scroll left";
  right.title = "Scroll right";
  const step = () => Math.max(160, track.clientWidth * 0.8);
  left.addEventListener("click", () => track.scrollBy({ left: -step(), behavior: "smooth" }));
  right.addEventListener("click", () => track.scrollBy({ left: step(), behavior: "smooth" }));

  // Hide an arrow when there's nothing more to scroll that way.
  const update = () => {
    const max = track.scrollWidth - track.clientWidth - 2;
    left.classList.toggle("hidden", track.scrollLeft <= 2);
    right.classList.toggle("hidden", track.scrollLeft >= max);
  };
  track.addEventListener("scroll", update);

  root.replaceChildren(left, track, right);
  requestAnimationFrame(update);
}
