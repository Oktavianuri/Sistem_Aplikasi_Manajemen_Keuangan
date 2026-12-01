document.addEventListener("DOMContentLoaded", function () {
  const inputDeskripsi = document.getElementById("deskripsi");
  const selectKategori = document.getElementById("kategori");
  const badgeRekomendasi = document.getElementById("nlp-rekomendasi");
  if (!inputDeskripsi) return;

  let timer = null;
  inputDeskripsi.addEventListener("input", function () {
    clearTimeout(timer);
    const teks = inputDeskripsi.value.trim();
    if (teks.length < 3) return;

    timer = setTimeout(async () => {
      try {
        const res = await fetch("/api/predict-category", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ deskripsi: teks }),
        });
        const data = await res.json();
        if (badgeRekomendasi && data.kategori) {
          const pct = Math.round((data.confidence || 0) * 100);
          badgeRekomendasi.textContent = `Rekomendasi NLP: ${data.kategori} (${pct}%)`;
        }
        if (selectKategori && data.kategori) {
          for (const opt of selectKategori.options) {
            if (opt.text.toLowerCase() === data.kategori.toLowerCase()) {
              selectKategori.value = opt.value;
              break;
            }
          }
        }
      } catch (err) {
        console.error("Gagal memanggil API NLP:", err);
      }
    }, 350);
  });
});
