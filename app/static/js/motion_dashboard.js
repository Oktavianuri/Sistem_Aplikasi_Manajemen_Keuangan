/* ==========================================================================
   Koreografi Animasi: Lenis + GSAP (ScrollTrigger & SplitText) + Motion
   Catatan: Elemen tetap terlihat 100% jika offline atau reduced-motion aktif.
   ========================================================================== */

(function initMotionAndScroll() {
  const prefersReduced =
    window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (prefersReduced) {
    return;
  }

  const hasGsap = typeof window.gsap !== "undefined";
  const hasScrollTrigger = typeof window.ScrollTrigger !== "undefined";
  const hasLenis = typeof window.Lenis !== "undefined";
  const hasSplitText = typeof window.SplitText !== "undefined";

  // 1. Sinkronisasi Lenis Smooth Scroll ke gsap.ticker per milidetik
  if (hasLenis && hasGsap) {
    if (hasScrollTrigger) {
      window.gsap.registerPlugin(window.ScrollTrigger);
    }

    const lenis = new window.Lenis({
      lerp: 0.085,
      smoothWheel: true,
      wheelMultiplier: 0.95,
    });

    if (hasScrollTrigger) {
      lenis.on("scroll", window.ScrollTrigger.update);
    }

    window.gsap.ticker.add((time) => {
      lenis.raf(time * 1000);
    });
    window.gsap.ticker.lagSmoothing(0);
    window.__lenis = lenis;
  } else if (hasGsap && hasScrollTrigger) {
    window.gsap.registerPlugin(window.ScrollTrigger);
  }

  // Helper memecah teks per kata (memakai GSAP SplitText jika tersedia, atau fallback bersih)
  function splitToWordNodes(el) {
    if (hasSplitText) {
      try {
        const split = new window.SplitText(el, {
          type: "words",
          wordsClass: "word-span",
        });
        return split.words;
      } catch (_err) {
        // Lanjut ke fallback aman
      }
    }
    const text = el.textContent.trim();
    if (!text) return [];
    const words = text.split(/\s+/);
    el.innerHTML = words
      .map((w) => `<span class="word-span">${w}</span>`)
      .join(" ");
    return el.querySelectorAll(".word-span");
  }

  // 2. GSAP Entrance & Word-by-Word Reveal saat halaman dibuka / scroll
  if (hasGsap) {
    // Above-the-fold header & kata pembuka
    const heroWords = document.querySelectorAll("[data-hero-words]");
    heroWords.forEach((el) => {
      const words = splitToWordNodes(el);
      if (words.length) {
        window.gsap.from(words, {
          opacity: 0,
          y: 14,
          duration: 0.65,
          stagger: 0.035,
          ease: "power3.out",
          clearProps: "transform,opacity",
        });
      }
    });

    // Entrance kartu KPI atas
    const heroCards = document.querySelectorAll("[data-hero-card]");
    if (heroCards.length) {
      window.gsap.from(heroCards, {
        opacity: 0,
        y: 18,
        scale: 0.985,
        duration: 0.7,
        stagger: 0.07,
        ease: "power3.out",
        clearProps: "transform,opacity",
      });
    }

    // Word-by-word reveal ketika di-scroll (ScrollTrigger)
    if (hasScrollTrigger) {
      document.querySelectorAll("[data-word-reveal]").forEach((el) => {
        const words = splitToWordNodes(el);
        if (!words.length) return;
        window.gsap.from(words, {
          opacity: 0,
          y: 12,
          duration: 0.55,
          stagger: 0.03,
          ease: "power3.out",
          clearProps: "transform,opacity",
          scrollTrigger: {
            trigger: el,
            start: "top 90%",
            once: true,
          },
        });
      });

      // ScrollTrigger reveal untuk section / card di bagian bawah
      document.querySelectorAll("[data-scroll-reveal]").forEach((el) => {
        window.gsap.from(el, {
          opacity: 0,
          y: 24,
          duration: 0.72,
          ease: "power3.out",
          clearProps: "transform,opacity",
          scrollTrigger: {
            trigger: el,
            start: "top 88%",
            once: true,
          },
        });
      });
    }
  }

  // 3. Motion (Vanilla JS ESM) untuk animasi masuk card & hover spring physics
  import("https://cdn.jsdelivr.net/npm/motion@12.0.0/+esm")
    .then(({ hover, animate, inView }) => {
      hover(".glass-card-interactive", (element) => {
        animate(
          element,
          { y: -4, scale: 1.01 },
          { type: "spring", stiffness: 360, damping: 24 }
        );
        return () => {
          animate(
            element,
            { y: 0, scale: 1 },
            { type: "spring", stiffness: 300, damping: 26 }
          );
        };
      });

      inView(".motion-stagger-card", (element) => {
        animate(
          element,
          { opacity: [0.6, 1], y: [10, 0] },
          { type: "spring", stiffness: 260, damping: 24 }
        );
      });
    })
    .catch(() => {
      // Fallback halus jika offline (CDN Motion tidak tersedia)
    });
})();
