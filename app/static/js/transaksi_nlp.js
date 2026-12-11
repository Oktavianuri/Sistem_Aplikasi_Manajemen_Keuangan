/* ==========================================================================
   Fetch API Live Auto-Kategorisasi NLP (FR-03) — Transaksi Form
   ========================================================================== */

(function initLiveNlpPrediction() {
  const inputDeskripsi = document.getElementById("deskripsi");
  const selectJenis = document.getElementById("jenis_transaksi");
  const selectKategori = document.getElementById("id_kategori");
  const badgeNlp = document.getElementById("nlp-feedback-pill");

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
    if (teks.length < 3) {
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

      if (data.id_kategori && !userManualOverride) {
        selectKategori.value = data.id_kategori;
      }

      const confPct = Math.round((data.confidence || 0) * 100);
      const sumberTxt =
        data.sumber === "personal_user"
          ? "Adaptasi Riwayat Anda"
          : data.sumber === "global_model"
          ? "Model NLP Global"
          : "Fallback Umum";

      badgeNlp.innerHTML = `
        <span class="pill-status pill-aman py-1 px-2">
          Rekomendasi NLP: <strong>${data.kategori}</strong> (${confPct}%) &bull; ${sumberTxt}
        </span>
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
      if (inputDeskripsi.value.trim().length >= 3) {
        requestPrediksi();
      }
    });
  }
})();
