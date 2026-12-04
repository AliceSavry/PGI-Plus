const carousel = document.querySelector("[data-carrousel]");

if (carousel) {
  const slides = [...carousel.querySelectorAll("[data-apercu]")];
  const choices = [...carousel.querySelectorAll("[data-choice]")];
  const controls = carousel.querySelector("[data-carrousel-controls]");
  const name = carousel.querySelector("[data-carrousel-name]");
  const category = carousel.querySelector("[data-carrousel-category]");
  const description = carousel.querySelector("[data-carrousel-description]");
  const download = carousel.querySelector("[data-carrousel-download]");
  let active = 0;

  function show(index) {
    active = (index + slides.length) % slides.length;
    const slide = slides[active];
    slides.forEach((element, position) => { element.hidden = position !== active; });
    choices.forEach((button, position) => {
      button.setAttribute("aria-pressed", String(position === active));
    });
    name.textContent = slide.dataset.name;
    category.textContent = slide.dataset.category;
    description.textContent = slide.dataset.description;
    download.setAttribute("href", slide.dataset.download);
    download.setAttribute("aria-label", `Choisir mon installateur de ${slide.dataset.name}`);
  }

  controls.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    show(button.hasAttribute("data-choice") ? Number(button.dataset.choice) : active + Number(button.dataset.step));
  });
  controls.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    show(active + (event.key === "ArrowRight" ? 1 : -1));
    choices[active].focus();
  });
  show(0);
  controls.hidden = false;
}
