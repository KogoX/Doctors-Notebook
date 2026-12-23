import QRCode from "qrcode";
import { PLAY_STORE_URL } from "./config.js";
import "./styles.css";

const dialog = document.querySelector(".install-dialog");
const backdrop = document.querySelector(".dialog-backdrop");
const playStoreLink = document.querySelector("#play-store-link");
const qrPanel = document.querySelector("#qr-panel");
const qrCanvas = document.querySelector("#install-qr");
const installDescription = document.querySelector("#install-description");
const installNote = document.querySelector("#install-note");

function configureInstallPanel() {
  if (!PLAY_STORE_URL) {
    qrPanel.classList.add("qr-unavailable");
    qrCanvas.hidden = true;
    document.querySelector("#qr-caption").textContent =
      "A scannable code will appear here when the app is published.";
    return;
  }

  playStoreLink.href = PLAY_STORE_URL;
  playStoreLink.classList.remove("is-disabled");
  playStoreLink.removeAttribute("aria-disabled");
  playStoreLink.target = "_blank";
  playStoreLink.rel = "noopener noreferrer";
  installDescription.textContent =
    "Open the Google Play listing on your phone, or scan the code with your phone camera.";
  installNote.textContent = "Available on Google Play.";
  QRCode.toCanvas(
    qrCanvas,
    PLAY_STORE_URL,
    { width: 200, margin: 1, color: { dark: "#1c1d1a", light: "#ffffff" } },
    (error) => {
      if (error) {
        qrPanel.classList.add("qr-unavailable");
        qrCanvas.hidden = true;
        document.querySelector("#qr-caption").textContent =
          "The QR code could not be generated. Use the Google Play link instead.";
      }
    }
  );
}

configureInstallPanel();

document.querySelectorAll("[data-open-install]").forEach((button) => {
  button.addEventListener("click", () => {
    dialog.showModal();
    backdrop.hidden = false;
    dialog.querySelector(".dialog-close").focus();
  });
});

function closeInstallDialog() {
  if (dialog.open) dialog.close();
  backdrop.hidden = true;
}

dialog.querySelector(".dialog-close").addEventListener("click", closeInstallDialog);
dialog.addEventListener("click", (event) => {
  if (event.target === dialog) closeInstallDialog();
});
dialog.addEventListener("close", () => {
  backdrop.hidden = true;
});

playStoreLink.addEventListener("click", (event) => {
  if (!PLAY_STORE_URL) event.preventDefault();
});

const menuToggle = document.querySelector(".menu-toggle");
const primaryNav = document.querySelector("#primary-nav");
menuToggle?.addEventListener("click", () => {
  const isOpen = menuToggle.getAttribute("aria-expanded") === "true";
  menuToggle.setAttribute("aria-expanded", String(!isOpen));
  menuToggle.setAttribute("aria-label", isOpen ? "Open navigation" : "Close navigation");
  primaryNav.classList.toggle("nav-open", !isOpen);
});

primaryNav?.querySelectorAll("a").forEach((link) => {
  link.addEventListener("click", () => {
    menuToggle?.setAttribute("aria-expanded", "false");
    menuToggle?.setAttribute("aria-label", "Open navigation");
    primaryNav.classList.remove("nav-open");
  });
});

const supportLink = document.querySelector("[data-support-email]");
if (supportLink && supportLink.dataset.supportEmail) {
  supportLink.href = `mailto:${supportLink.dataset.supportEmail}`;
  supportLink.hidden = false;
}
