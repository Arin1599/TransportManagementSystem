
// Lightweight modal utility
export function openModal({ title = 'Form', contentHTML = '', onOpen = null }) {
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `
    <div class="modal" role="dialog" aria-modal="true">
      <header>
        <h2>${title}</h2>
        <button class="modal-close" aria-label="Close">&times;</button>
      </header>
      <div class="modal-content">${contentHTML}</div>
    </div>`;
  document.body.appendChild(overlay);

  const closeBtn = overlay.querySelector('.modal-close');
  closeBtn.addEventListener('click', () => overlay.remove());
  overlay.addEventListener('click', (e) => {
    if (e.target === overlay) overlay.remove();
  });

  if (typeof onOpen === 'function') onOpen(overlay);
  return overlay; // caller can bind submit handlers, etc.
}

export function closeModal(overlay) {
  if (overlay && overlay.remove) overlay.remove();
}
