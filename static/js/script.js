// =============================================================
// PlacePro — Global Frontend Interactions
// =============================================================

document.addEventListener('DOMContentLoaded', function () {

  // ---------- 1. Loading Spinner ----------
  const loader = document.getElementById('pagePreloader');
  if (loader) {
    window.addEventListener('load', function () {
      setTimeout(() => {
        loader.style.opacity = '0';
        setTimeout(() => loader.remove(), 400);
      }, 200);
    });
  }

  // ---------- 2. Scroll Reveal ----------
  const autoRevealSelectors = [
    '.feature-card',
    '.process-card',
    '.success-card',
    '.announcement-card',
    '.company-list-card',
    '.opportunity-card',
    '.aptitude-card',
    '.student-panel',
    '.about-purpose-card',
    '.about-feature-card',
    '.admin-stat-card',
    '.admin-section-card'
  ];
  document.querySelectorAll(autoRevealSelectors.join(',')).forEach((el, idx) => {
    if (!el.classList.contains('reveal')) {
      el.classList.add('reveal');
      el.style.transitionDelay = `${(idx % 4) * 60}ms`;
    }
  });

  const revealEls = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window) {
    const revealObserver = new IntersectionObserver((entries) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          entry.target.classList.add('active');
          revealObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -20px 0px' });
    revealEls.forEach(el => revealObserver.observe(el));
  } else {
    revealEls.forEach(el => el.classList.add('active'));
  }

  // ---------- 3. Animated Counters ----------
  const counters = document.querySelectorAll('.counter');
  const counterObserver = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        animateCounter(entry.target);
        counterObserver.unobserve(entry.target);
      }
    });
  }, { threshold: 0.5 });
  counters.forEach(el => counterObserver.observe(el));

  function animateCounter(el) {
    const target = parseInt(el.getAttribute('data-target'), 10) || 0;
    const suffix = el.getAttribute('data-suffix') || '';
    const duration = 1400;
    const start = performance.now();

    function tick(now) {
      const progress = Math.min((now - start) / duration, 1);
      const value = Math.floor(progress * target);
      el.textContent = value + suffix;
      if (progress < 1) requestAnimationFrame(tick);
      else el.textContent = target + suffix;
    }
    requestAnimationFrame(tick);
  }

  // ---------- 4. Back To Top Button ----------
  const backToTop = document.getElementById('backToTop');
  if (backToTop) {
    window.addEventListener('scroll', function () {
      if (window.scrollY > 400) backToTop.classList.add('show');
      else backToTop.classList.remove('show');
    });
    backToTop.addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  }

  // ---------- 5. Navbar shrink-on-scroll (subtle) ----------
  const nav = document.querySelector('.navbar-glass');
  if (nav) {
    window.addEventListener('scroll', function () {
      if (window.scrollY > 40) {
        nav.style.boxShadow = '0 6px 28px rgba(79, 70, 229, 0.12)';
      } else {
        nav.style.boxShadow = '0 4px 24px rgba(79, 70, 229, 0.06)';
      }
    });
  }

  // ---------- 6. Bootstrap form validation styling ----------
  const forms = document.querySelectorAll('.needs-validation');
  forms.forEach(form => {
    form.addEventListener('submit', function (event) {
      if (!form.checkValidity()) {
        event.preventDefault();
        event.stopPropagation();
      }
      form.classList.add('was-validated');
    });
  });

  // ---------- 7. Auto-dismiss alerts ----------
  document.querySelectorAll('.alert-auto-dismiss').forEach(alertEl => {
    setTimeout(() => {
      alertEl.classList.remove('show');
      setTimeout(() => alertEl.remove(), 300);
    }, 4500);
  });

  // ---------- 8. Aptitude Test Countdown Timer ----------
  const testForm = document.getElementById('aptitudeTestForm');
  const countdownWrap = document.getElementById('testCountdown');
  const countdownText = document.getElementById('testCountdownText');
  if (testForm && countdownWrap && countdownText) {
    const mins = parseInt(countdownWrap.getAttribute('data-duration-minutes'), 10) || 30;
    let remainingSeconds = mins * 60;
    let autoSubmitting = false;

    const formatTime = (secs) => {
      const m = Math.floor(secs / 60);
      const s = secs % 60;
      return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    };

    countdownText.textContent = formatTime(remainingSeconds);

    const timerId = setInterval(() => {
      remainingSeconds -= 1;
      if (remainingSeconds <= 120) {
        countdownWrap.classList.add('is-warning');
      }
      if (remainingSeconds <= 0) {
        clearInterval(timerId);
        countdownText.textContent = '00:00';
        autoSubmitting = true;
        testForm.submit();
        return;
      }
      countdownText.textContent = formatTime(remainingSeconds);
    }, 1000);

    testForm.addEventListener('submit', function (event) {
      if (!autoSubmitting && !window.confirm('Are you sure you want to submit your test?')) {
        event.preventDefault();
      }
    });
  }

  // ---------- 9. File Upload Filename Preview ----------
  document.querySelectorAll('.apply-upload-box input[type="file"]').forEach(input => {
    input.addEventListener('change', function () {
      const box = input.closest('.apply-upload-box');
      if (!box) return;
      let badge = box.querySelector('.apply-file-selected');
      if (input.files && input.files.length > 0) {
        if (!badge) {
          badge = document.createElement('span');
          badge.className = 'apply-file-selected';
          box.appendChild(badge);
        }
        badge.innerHTML = '<i class="bi bi-file-earmark-check"></i> ';
        badge.appendChild(document.createTextNode(input.files[0].name));
      } else if (badge) {
        badge.remove();
      }
    });
  });

  // ---------- 10. Resume Analyzer Drag & Drop + Progress + Gauges ----------
  const prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const analyzerForm = document.getElementById('resumeAnalyzerForm');
  const dropzone = document.getElementById('resumeDropzone');
  const fileInput = analyzerForm ? analyzerForm.querySelector('input[type="file"]') : null;
  const selectedFileChip = document.getElementById('selectedFileChip');
  const selectedFileName = document.getElementById('selectedFileName');
  const selectedFileSize = document.getElementById('selectedFileSize');
  const clearFileBtn = document.getElementById('clearSelectedFile');
  const clientFileError = document.getElementById('clientFileError');
  const profileCheckbox = analyzerForm ? analyzerForm.querySelector('input[name="use_profile_resume"]') : null;
  const profileToggleBox = document.getElementById('profileResumeToggleBox');

  const showClientFileError = (msg) => {
    if (!clientFileError) return;
    if (msg) {
      clientFileError.textContent = msg;
      clientFileError.classList.remove('d-none');
    } else {
      clientFileError.textContent = '';
      clientFileError.classList.add('d-none');
    }
  };

  const updateDropzonePreview = () => {
    if (!fileInput || !dropzone || !selectedFileChip) return;
    const file = fileInput.files && fileInput.files[0];
    if (!file) {
      dropzone.classList.remove('has-file');
      selectedFileChip.classList.add('d-none');
      return;
    }

    const lower = file.name.toLowerCase();
    if (!lower.endsWith('.pdf') && !lower.endsWith('.docx')) {
      showClientFileError('Only PDF (.pdf) and Word (.docx) files are supported.');
      fileInput.value = '';
      dropzone.classList.remove('has-file');
      selectedFileChip.classList.add('d-none');
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      showClientFileError('File size must not exceed 5 MB.');
      fileInput.value = '';
      dropzone.classList.remove('has-file');
      selectedFileChip.classList.add('d-none');
      return;
    }

    showClientFileError('');
    dropzone.classList.add('has-file');
    selectedFileName.textContent = file.name;
    selectedFileSize.textContent = `(${(file.size / 1024).toFixed(0)} KB)`;
    selectedFileChip.classList.remove('d-none');

    if (profileCheckbox && profileCheckbox.checked) {
      profileCheckbox.checked = false;
      if (profileToggleBox) profileToggleBox.classList.remove('is-active');
    }
  };

  if (dropzone && fileInput) {
    dropzone.addEventListener('click', (e) => {
      if (clearFileBtn && (e.target === clearFileBtn || clearFileBtn.contains(e.target))) return;
      fileInput.click();
    });

    dropzone.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        fileInput.click();
      }
    });

    ['dragenter', 'dragover'].forEach(evtName => {
      dropzone.addEventListener(evtName, (e) => {
        e.preventDefault();
        dropzone.classList.add('is-dragover');
      });
    });

    ['dragleave', 'drop'].forEach(evtName => {
      dropzone.addEventListener(evtName, (e) => {
        e.preventDefault();
        dropzone.classList.remove('is-dragover');
      });
    });

    dropzone.addEventListener('drop', (e) => {
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
        try {
          fileInput.files = e.dataTransfer.files;
        } catch (err) {
          // Fallback if browser blocks programmatic FileList assignment
        }
        updateDropzonePreview();
      }
    });

    fileInput.addEventListener('change', updateDropzonePreview);
  }

  if (clearFileBtn && fileInput) {
    clearFileBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      fileInput.value = '';
      showClientFileError('');
      updateDropzonePreview();
    });
  }

  if (profileCheckbox && profileToggleBox) {
    const syncProfileBox = () => {
      profileToggleBox.classList.toggle('is-active', profileCheckbox.checked);
    };
    syncProfileBox();
    profileCheckbox.addEventListener('change', () => {
      syncProfileBox();
      if (profileCheckbox.checked && fileInput && fileInput.value) {
        fileInput.value = '';
        updateDropzonePreview();
      }
    });
  }

  if (analyzerForm) {
    analyzerForm.addEventListener('submit', () => {
      const loadingPanel = document.getElementById('analyzerLoadingPanel');
      const progressBar = document.getElementById('analyzerProgressBar');
      const progressPct = document.getElementById('analyzerProgressPct');
      const loadingTitle = document.getElementById('analyzerLoadingTitle');
      const loadingSubtitle = document.getElementById('analyzerLoadingSubtitle');
      const submitBtn = document.getElementById('analyzeSubmitBtn');

      if (submitBtn) submitBtn.disabled = true;
      if (loadingPanel && progressBar && progressPct) {
        loadingPanel.classList.remove('d-none');
        let pct = 20;
        const stages = [
          { at: 45, title: 'Scanning ATS structure & skills...', sub: 'Matching technical and soft skills against target job.' },
          { at: 78, title: 'Generating personalized insights...', sub: 'Running Gemini AI / local ATS evaluation.' }
        ];
        let stageIdx = 0;
        setInterval(() => {
          pct = Math.min(92, pct + 7);
          progressBar.style.width = `${pct}%`;
          progressBar.setAttribute('aria-valuenow', String(pct));
          progressPct.textContent = `${pct}%`;
          if (stageIdx < stages.length && pct >= stages[stageIdx].at) {
            if (loadingTitle) loadingTitle.textContent = stages[stageIdx].title;
            if (loadingSubtitle) loadingSubtitle.textContent = stages[stageIdx].sub;
            stageIdx += 1;
          }
        }, 420);
      }
    });
  }

  // Delete confirmation modal wiring
  const deleteModal = document.getElementById('deleteAnalysisModal');
  if (deleteModal) {
    deleteModal.addEventListener('show.bs.modal', (event) => {
      const trigger = event.relatedTarget;
      if (!trigger) return;
      const deleteUrl = trigger.getAttribute('data-delete-url') || '';
      const fileName = trigger.getAttribute('data-file-name') || 'this resume';
      const formEl = document.getElementById('deleteAnalysisForm');
      const nameEl = document.getElementById('deleteModalFileName');
      if (formEl) formEl.setAttribute('action', deleteUrl);
      if (nameEl) nameEl.textContent = fileName;
    });
  }

  // Animated circular ATS gauge, horizontal bars, and score counters
  document.querySelectorAll('.analyzer-gauge-wrap').forEach(wrap => {
    const score = Math.max(0, Math.min(100, parseInt(wrap.getAttribute('data-score'), 10) || 0));
    const circle = wrap.querySelector('.analyzer-gauge-fill');
    if (!circle) return;
    const circumference = 2 * Math.PI * 52;
    const targetOffset = circumference - (score / 100) * circumference;
    if (prefersReducedMotion) {
      circle.style.strokeDashoffset = String(targetOffset);
    } else {
      requestAnimationFrame(() => {
        circle.style.strokeDashoffset = String(targetOffset);
      });
    }
  });

  document.querySelectorAll('.analyzer-animated-bar').forEach(bar => {
    const targetWidth = bar.getAttribute('data-target-width') || '0%';
    if (prefersReducedMotion) {
      bar.style.width = targetWidth;
    } else {
      requestAnimationFrame(() => {
        bar.style.width = targetWidth;
      });
    }
  });

  document.querySelectorAll('.analyzer-score-counter').forEach(counter => {
    const target = parseInt(counter.getAttribute('data-target'), 10) || 0;
    if (prefersReducedMotion) {
      counter.textContent = String(target);
      return;
    }
    const duration = 900;
    const start = performance.now();
    const step = (now) => {
      const progress = Math.min((now - start) / duration, 1);
      counter.textContent = String(Math.floor(progress * target));
      if (progress < 1) requestAnimationFrame(step);
      else counter.textContent = String(target);
    };
    requestAnimationFrame(step);
  });

});

// Why PlacePro scroll animation
document.addEventListener("DOMContentLoaded", function () {
    const section = document.querySelector(".why-placepro-section");

    if (!section) return;

    const observer = new IntersectionObserver(
        function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    section.classList.add("show-animations");
                    observer.unobserve(section);
                }
            });
        },
        {
            threshold: 0.2
        }
    );

    observer.observe(section);
});

document.addEventListener("DOMContentLoaded", function () {

    const slider = document.querySelector(".success-slider");

    if (!slider) return;

    const slides = slider.querySelectorAll(".success-slide");
    const dots = slider.querySelectorAll(".success-dots button");

    const nextBtn = slider.querySelector(".success-next");
    const prevBtn = slider.querySelector(".success-prev");

    let currentIndex = 0;
    let slideTimer;

    function showSlide(index) {

        slides.forEach(slide => slide.classList.remove("active"));
        dots.forEach(dot => dot.classList.remove("active"));

        currentIndex = (index + slides.length) % slides.length;

        slides[currentIndex].classList.add("active");
        dots[currentIndex].classList.add("active");
    }

    function startSlideshow() {
        clearInterval(slideTimer);

        slideTimer = setInterval(function () {
            showSlide(currentIndex + 1);
        }, 10000);
    }

    nextBtn.addEventListener("click", function () {
        showSlide(currentIndex + 1);
        startSlideshow();
    });

    prevBtn.addEventListener("click", function () {
        showSlide(currentIndex - 1);
        startSlideshow();
    });

    dots.forEach((dot, index) => {
        dot.addEventListener("click", function () {
            showSlide(index);
            startSlideshow();
        });
    });

    startSlideshow();
});
