(() => {
  "use strict";
  const live = document.querySelector("[data-live]");
  if (live) {
    setInterval(async () => {
      if (document.hidden) return;
      try {
        const stats = await (await fetch(live.dataset.live)).json();
        live.querySelectorAll("[data-key]").forEach((el) => (el.textContent = stats[el.dataset.key]));
      } catch { /* keep last values */ }
    }, 20000);
  }

  const video = document.getElementById("video");
  if (!video) return;
  const canvas = document.getElementById("frame");
  const context = canvas.getContext("2d", { willReadFrequently: true });
  const status = document.getElementById("scan-status");
  let found = false;

  // Only follow this app's own member-pass path, never an arbitrary URL from a QR code.
  const handle = (text) => {
    const match = /\/attendance\/scan\/([A-Za-z0-9_-]{16,64})\/?$/.exec(text.trim());
    if (!match) { status.textContent = "That is not a member pass."; return false; }
    found = true;
    status.textContent = "Member pass found…";
    navigator.vibrate?.(80);
    window.location.assign(`/attendance/scan/${match[1]}/`);
    return true;
  };

  const decode = (source, width, height) => {
    const scale = Math.min(1, 800 / Math.max(width, height));
    canvas.width = width * scale;
    canvas.height = height * scale;
    context.drawImage(source, 0, 0, canvas.width, canvas.height);
    const image = context.getImageData(0, 0, canvas.width, canvas.height);
    return jsQR(image.data, image.width, image.height)?.data;
  };

  const tick = () => {
    if (found) return;
    if (video.readyState >= 2) {
      const text = decode(video, video.videoWidth, video.videoHeight);
      if (text) handle(text);
    }
    setTimeout(() => requestAnimationFrame(tick), 120);
  };

  document.getElementById("start").addEventListener("click", async (event) => {
    if (!navigator.mediaDevices?.getUserMedia) {
      status.textContent = "Live camera is unavailable here (HTTPS is required). Use “Scan from photo”.";
      return;
    }
    try {
      video.srcObject = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } } });
      await video.play();
      event.target.closest("button").hidden = true;
      status.textContent = "Point the camera at the member's QR code.";
      tick();
    } catch {
      status.textContent = "Camera permission was refused or no camera was found.";
    }
  });

  document.getElementById("photo").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    const image = await createImageBitmap(file);
    const text = decode(image, image.width, image.height);
    if (text) handle(text);
    else status.textContent = "No QR code found in that photo.";
  });
})();
