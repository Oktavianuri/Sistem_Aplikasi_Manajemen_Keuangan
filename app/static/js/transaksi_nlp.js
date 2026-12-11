/* ==========================================================================
   Fetch API Live Auto-Kategorisasi NLP (FR-03) — Kompatibel dengan transaksi.html
   ========================================================================== */

(function initLiveNlpPrediction() {
  function setup() {
    const inputDeskripsi = document.getElementById("deskripsi");
    const selectJenis =
      document.getElementById("jenis_transaksi") ||
      document.querySelector('select[name="jenis_transaksi"]');
    const selectKategori =
      document.getElementById("kategori") ||
      document.getElementById("id_kategori");
    const badgeNlp =
      document.getElementById("nlp-rekomendasi") ||
      document.getElementById("nlp-feedback-pill");

    if (!inputDeskripsi || !selectKategori || !badgeNlp) {
      return;
    }

    let debounceTimer = null;
    let userManualOverride = false;

    selectKategori.addEventListener("change", () => {
      userManualOverride = true;
      badgeNlp.innerHTML =
        '<span class="text-secondary">Kategori disesuaikan manual oleh Anda.</span>';
    });

    async function requestPrediksi() {
      const teks = inputDeskripsi.value.trim();
      if (teks.length < 2) {
        badgeNlp.innerHTML =
          '<span class="text-muted">Ketik deskripsi transaksi untuk rekomendasi kategori otomatis (NLP).</span>';
        return;
      }

      badgeNlp.innerHTML =
        '<span class="text-muted">Menganalisis deskripsi transaksi...</span>';

      try {
        const resp = await fetch("/api/predict-category", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            deskripsi: teks,
            jenis_transaksi: selectJenis ? selectJenis.value : null,
          }),
        });

        if (!resp.ok) return;
        const data = await resp.json();

        if (!userManualOverride) {
          if (data.id_kategori) {
            selectKategori.value = data.id_kategori;
          }
          if ((!selectKategori.value || selectKategori.value !== data.id_kategori) && data.kategori) {
            for (const opt of selectKategori.options) {
              if (opt.text.trim().toLowerCase() === data.kategori.toLowerCase()) {
                selectKategori.value = opt.value;
                break;
              }
            }
          }
        }

        const confPct = Math.round((data.confidence || 0) * 100);
        const sumberTxt =
          data.sumber === "personal_user"
            ? "Adaptasi Riwayat Anda"
            : data.sumber === "global_model"
            ? "Model NLP Global"
            : "Fallback Umum";

        const isLow = Boolean(data.is_low_confidence || confPct < 45);
        const textCls = isLow ? "text-warning" : "text-primary";

        let altHint = "";
        if (isLow && Array.isArray(data.alternatif) && data.alternatif.length > 1) {
          const alt = data.alternatif[1];
          const altPct = Math.round((alt.confidence || 0) * 100);
          altHint = `<div class="text-muted mt-1" style="font-size:0.75rem;">Keyakinan rendah — alternatif: ${alt.kategori} (${altPct}%). Anda bisa ubah manual.</div>`;
        }

        badgeNlp.innerHTML = `
          <span class="${textCls}">
            Rekomendasi NLP: <strong>${data.kategori}</strong> (${confPct}%) &bull; ${sumberTxt}
          </span>
          ${altHint}
        `;
      } catch (_err) {
        badgeNlp.innerHTML =
          '<span class="text-muted">Pilih kategori secara manual jika prediksi belum tersedia.</span>';
      }
    }

    inputDeskripsi.addEventListener("input", () => {
      userManualOverride = false;
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(requestPrediksi, 280);
    });

    if (selectJenis) {
      selectJenis.addEventListener("change", () => {
        userManualOverride = false;
        if (inputDeskripsi.value.trim().length >= 2) {
          requestPrediksi();
        }
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setup);
  } else {
    setup();
  }
})();
