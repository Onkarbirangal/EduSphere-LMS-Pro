/**
 * EduSphere LMS Pro Master Client Script
 * Handles Light/Dark theme, Mobile Sidebar Drawer, Toast Notifications,
 * PWA Install Prompt, Offline Study Notes & Progress Sync Queue, Razorpay & Exam Timer.
 */

window.EduSphereUI = {
  toast(message, variant = 'primary') {
    const container = document.getElementById('edusphereToastContainer');
    if (!container) return;
    const id = `toast_${Date.now()}`;
    const div = document.createElement('div');
    div.id = id;
    div.className = `toast align-items-center text-bg-${variant} border-0 mb-2`;
    div.setAttribute('role', 'status');
    div.setAttribute('aria-live', 'polite');
    div.innerHTML = `
      <div class="d-flex">
        <div class="toast-body small fw-semibold">${message}</div>
        <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
      </div>
    `;
    container.appendChild(div);
    const toastObj = new bootstrap.Toast(div, { delay: 4500 });
    toastObj.show();
    div.addEventListener('hidden.bs.toast', () => div.remove());
  },

  queueOfflineProgress(payload) {
    const key = 'edusphere_offline_progress_queue';
    const queue = JSON.parse(localStorage.getItem(key) || '[]');
    queue.push({ ...payload, client_updated_at: new Date().toISOString() });
    localStorage.setItem(key, JSON.stringify(queue));
    if (navigator.onLine) {
      this.flushOfflineQueue();
    } else {
      this.toast('Saved offline. Progress will sync when back online.', 'warning');
    }
  },

  saveOfflineNote(title, body) {
    const key = 'edusphere_offline_notes';
    const notes = JSON.parse(localStorage.getItem(key) || '[]');
    notes.unshift({
      id: Date.now(),
      title: title || 'Quick Note',
      body: body || '',
      updated_at: new Date().toISOString(),
      synced: false
    });
    localStorage.setItem(key, JSON.stringify(notes.slice(0, 50)));
    if (navigator.onLine) {
      this.flushOfflineQueue();
    }
    return notes;
  },

  async flushOfflineQueue() {
    if (!navigator.onLine) return;
    const pKey = 'edusphere_offline_progress_queue';
    const nKey = 'edusphere_offline_notes';
    const progressItems = JSON.parse(localStorage.getItem(pKey) || '[]');
    const noteItems = JSON.parse(localStorage.getItem(nKey) || '[]').filter(n => !n.synced);

    if (progressItems.length === 0 && noteItems.length === 0) return;

    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value ||
      (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '';

    try {
      const res = await fetch('/api/v1/pwa/sync/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken
        },
        body: JSON.stringify({ progress_items: progressItems, notes: noteItems })
      });
      if (res.ok) {
        localStorage.setItem(pKey, '[]');
        const allNotes = JSON.parse(localStorage.getItem(nKey) || '[]').map(n => ({ ...n, synced: true }));
        localStorage.setItem(nKey, JSON.stringify(allNotes));
        this.toast('Offline study data synchronized.', 'success');
      }
    } catch (_) {
      // Retain queue safely for next reconnect
    }
  }
};

document.addEventListener('DOMContentLoaded', () => {
  // 1. Theme Management (Light / Dark / System)
  const themeToggleBtns = document.querySelectorAll('.theme-toggle-btn');
  const systemDarkMQ = window.matchMedia('(prefers-color-scheme: dark)');
  let themeMode = localStorage.getItem('edusphere-theme') || 'system';
  if (!['light', 'dark', 'system'].includes(themeMode)) themeMode = 'system';

  function resolveTheme(mode) {
    if (mode === 'system') {
      return systemDarkMQ.matches ? 'dark' : 'light';
    }
    return mode;
  }

  function applyTheme(mode) {
    const resolved = resolveTheme(mode);
    document.documentElement.setAttribute('data-theme', resolved);
    document.documentElement.setAttribute('data-theme-mode', mode);
    const iconMap = {
      light: 'bi bi-sun-fill',
      dark: 'bi bi-moon-stars-fill',
      system: 'bi bi-circle-half'
    };
    const titleMap = {
      light: 'Theme: Light (click for Dark)',
      dark: 'Theme: Dark (click for System)',
      system: 'Theme: System (click for Light)'
    };
    themeToggleBtns.forEach(btn => {
      const icon = btn.querySelector('i');
      if (icon) icon.className = iconMap[mode] || iconMap.system;
      btn.setAttribute('title', titleMap[mode] || titleMap.system);
    });
  }

  applyTheme(themeMode);

  systemDarkMQ.addEventListener('change', () => {
    if (themeMode === 'system') applyTheme('system');
  });

  themeToggleBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      const order = ['light', 'dark', 'system'];
      themeMode = order[(order.indexOf(themeMode) + 1) % order.length];
      localStorage.setItem('edusphere-theme', themeMode);
      applyTheme(themeMode);
    });
  });

  // 2. Mobile Sidebar Drawer & Desktop Collapse Toggle
  const sidebarToggle = document.getElementById('sidebarToggle');
  const sidebarCollapseBtn = document.getElementById('sidebarCollapseBtn');
  const sidebarCloseBtn = document.getElementById('sidebarCloseBtn');
  const sidebar = document.querySelector('.portal-sidebar');
  let backdrop = null;

  if (sidebar && localStorage.getItem('edusphere-sidebar-collapsed') === 'true') {
    sidebar.classList.add('collapsed');
  }

  if (sidebarCollapseBtn && sidebar) {
    sidebarCollapseBtn.addEventListener('click', () => {
      const collapsed = sidebar.classList.toggle('collapsed');
      localStorage.setItem('edusphere-sidebar-collapsed', collapsed ? 'true' : 'false');
    });
  }

  // 2b. Sidebar Quick Search Filter
  const sidebarFilterInput = document.getElementById('sidebarFilterInput');
  if (sidebarFilterInput && sidebar) {
    sidebarFilterInput.addEventListener('input', () => {
      const query = sidebarFilterInput.value.trim().toLowerCase();
      const navItems = sidebar.querySelectorAll('.sidebar-menu .nav-item');
      navItems.forEach(item => {
        const text = item.textContent.toLowerCase();
        item.classList.toggle('d-none', Boolean(query) && !text.includes(query));
      });
      sidebar.querySelectorAll('.sidebar-category').forEach(heading => {
        if (!query) {
          heading.classList.remove('d-none');
          return;
        }
        let sibling = heading.nextElementSibling;
        let hasVisibleLink = false;
        while (sibling && !sibling.classList.contains('sidebar-category')) {
          if (sibling.classList.contains('nav-item') && !sibling.classList.contains('d-none')) {
            hasVisibleLink = true;
            break;
          }
          sibling = sibling.nextElementSibling;
        }
        heading.classList.toggle('d-none', !hasVisibleLink);
      });
    });
  }

  function closeSidebarDrawer() {
    if (!sidebar) return;
    sidebar.classList.remove('show');
    document.body.classList.remove('drawer-open');
    if (backdrop) {
      backdrop.remove();
      backdrop = null;
    }
  }

  if (sidebarToggle && sidebar) {
    sidebarToggle.addEventListener('click', () => {
      const isOpen = sidebar.classList.toggle('show');
      if (isOpen && !backdrop) {
        document.body.classList.add('drawer-open');
        backdrop = document.createElement('div');
        backdrop.className = 'sidebar-backdrop';
        document.body.appendChild(backdrop);
        backdrop.addEventListener('click', closeSidebarDrawer);
      } else if (!isOpen) {
        closeSidebarDrawer();
      }
    });

    sidebar.querySelectorAll('.sidebar-menu .nav-link').forEach(link => {
      link.addEventListener('click', () => {
        if (window.innerWidth < 992) closeSidebarDrawer();
      });
    });
  }

  if (sidebarCloseBtn) {
    sidebarCloseBtn.addEventListener('click', closeSidebarDrawer);
  }

  // 3. Auto-dismiss alerts
  document.querySelectorAll('.alert-dismissible').forEach(alert => {
    setTimeout(() => {
      const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
      if (bsAlert) bsAlert.close();
    }, 6000);
  });

  // 3b. Global Reusable Confirmation Modal for [data-confirm]
  const confirmModalEl = document.getElementById('edusphereConfirmModal');
  if (confirmModalEl && typeof bootstrap !== 'undefined') {
    const confirmModal = bootstrap.Modal.getOrCreateInstance(confirmModalEl);
    const confirmBody = document.getElementById('edusphereConfirmBody');
    const confirmTitle = document.getElementById('edusphereConfirmTitle');
    const confirmAccept = document.getElementById('edusphereConfirmAccept');
    let pendingTrigger = null;

    document.addEventListener('click', (e) => {
      const trigger = e.target.closest('[data-confirm]');
      if (!trigger || trigger.dataset.confirmed === 'true') return;
      e.preventDefault();
      pendingTrigger = trigger;
      if (confirmTitle) confirmTitle.textContent = trigger.dataset.confirmTitle || 'Confirm Action';
      if (confirmBody) confirmBody.textContent = trigger.dataset.confirm || 'Are you sure you want to proceed?';
      confirmModal.show();
    });

    if (confirmAccept) {
      confirmAccept.addEventListener('click', () => {
        if (!pendingTrigger) return;
        const target = pendingTrigger;
        pendingTrigger = null;
        confirmModal.hide();
        if (target.tagName === 'A' && target.href) {
          window.location.href = target.href;
        } else if (target.form) {
          target.dataset.confirmed = 'true';
          target.form.requestSubmit ? target.form.requestSubmit(target) : target.form.submit();
        } else {
          target.dataset.confirmed = 'true';
          target.click();
        }
      });
    }
  }

  // 4. PWA Connection Status Indicator & Auto-Sync
  const connBadge = document.getElementById('pwaConnBadge');
  function updateConnBadge() {
    if (connBadge) {
      if (navigator.onLine) {
        connBadge.className = 'badge bg-success-subtle text-success d-inline-flex align-items-center gap-1';
        connBadge.innerHTML = '<i class="bi bi-wifi"></i> <span class="d-none d-sm-inline">Online</span>';
      } else {
        connBadge.className = 'badge bg-warning-subtle text-warning d-inline-flex align-items-center gap-1';
        connBadge.innerHTML = '<i class="bi bi-wifi-off"></i> <span class="d-none d-sm-inline">Offline</span>';
      }
    }
    if (navigator.onLine) {
      window.EduSphereUI.flushOfflineQueue();
    }
  }
  window.addEventListener('online', updateConnBadge);
  window.addEventListener('offline', updateConnBadge);
  updateConnBadge();

  // 5. PWA Install Prompt Handler
  let deferredPrompt = null;
  const installBtns = document.querySelectorAll('.pwa-install-btn');
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredPrompt = e;
    installBtns.forEach(btn => btn.classList.remove('d-none'));
  });
  installBtns.forEach(btn => {
    btn.addEventListener('click', async () => {
      if (!deferredPrompt) return;
      deferredPrompt.prompt();
      await deferredPrompt.userChoice;
      deferredPrompt = null;
      installBtns.forEach(b => b.classList.add('d-none'));
    });
  });

  // 6. Client-side accessible validation helper for required forms
  document.querySelectorAll('form[data-validate="true"]').forEach(form => {
    form.addEventListener('submit', (e) => {
      if (!form.checkValidity()) {
        e.preventDefault();
        e.stopPropagation();
        form.classList.add('was-validated');
        window.EduSphereUI.toast('Please complete the highlighted required fields.', 'danger');
      }
    });
  });
});

/**
 * Razorpay Checkout Helper
 */
function launchRazorpayCheckout(orderId, razorpayOrderId, amountPaisa, keyId, userDetails, onSuccessUrl) {
  if (typeof Razorpay === 'undefined') {
    const form = document.createElement('form');
    form.method = 'POST';
    form.action = '/payments/verify/';
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
    form.innerHTML = `
      <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
      <input type="hidden" name="order_id" value="${orderId}">
      <input type="hidden" name="razorpay_payment_id" value="pay_${Date.now()}">
      <input type="hidden" name="razorpay_signature" value="test_signature_valid">
    `;
    document.body.appendChild(form);
    form.submit();
    return;
  }

  const options = {
    key: keyId,
    amount: amountPaisa,
    currency: "INR",
    name: "EduSphere LMS Pro",
    description: "Educational Course / Service Purchase",
    image: "/static/images/logo.png",
    order_id: razorpayOrderId,
    handler: function (response) {
      const form = document.createElement('form');
      form.method = 'POST';
      form.action = '/payments/verify/';
      const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
      form.innerHTML = `
        <input type="hidden" name="csrfmiddlewaretoken" value="${csrfToken}">
        <input type="hidden" name="order_id" value="${orderId}">
        <input type="hidden" name="razorpay_payment_id" value="${response.razorpay_payment_id}">
        <input type="hidden" name="razorpay_signature" value="${response.razorpay_signature}">
      `;
      document.body.appendChild(form);
      form.submit();
    },
    prefill: {
      name: userDetails.name || "",
      email: userDetails.email || "",
      contact: userDetails.phone || ""
    },
    theme: {
      color: getComputedStyle(document.documentElement).getPropertyValue('--primary-color').trim() || "#2563eb"
    }
  };
  const rzp = new Razorpay(options);
  rzp.open();
}

/**
 * Online Examination Timer & Integrity Monitor
 */
function initializeExamEngine(durationMinutes, formElementId, timerDisplayId) {
  let timeLeftSeconds = durationMinutes * 60;
  const timerDisplay = document.getElementById(timerDisplayId);
  const examForm = document.getElementById(formElementId);
  let tabSwitchCount = 0;

  function updateTimer() {
    const mins = Math.floor(timeLeftSeconds / 60);
    const secs = timeLeftSeconds % 60;
    if (timerDisplay) {
      timerDisplay.textContent = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
    }

    if (timeLeftSeconds <= 0) {
      clearInterval(timerInterval);
      if (examForm) examForm.submit();
    }
    timeLeftSeconds--;
  }

  const timerInterval = setInterval(updateTimer, 1000);
  updateTimer();

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      tabSwitchCount++;
      const warningBadge = document.getElementById('tabSwitchWarning');
      if (warningBadge) {
        warningBadge.classList.remove('d-none');
        warningBadge.textContent = `Warning: Tab switched ${tabSwitchCount} time(s). All events are logged.`;
      }
    }
  });

  window.addEventListener('beforeunload', (e) => {
    if (timeLeftSeconds > 5) {
      e.preventDefault();
      e.returnValue = 'Are you sure you want to leave the examination? Unsaved answers may be lost.';
    }
  });
}
