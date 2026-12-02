const TOKEN = (document.querySelector('meta[name=token]') || {}).content || '';
async function kirim(url, data) {
  const r = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Token': TOKEN}, body: JSON.stringify(data || {})});
  return r.json();
}
function dialog(judul, teks, tombol) {
  return new Promise(res => {
    const m = document.createElement('div'); m.className = 'modal buka';
    const k = document.createElement('div'); k.className = 'kotak'; m.appendChild(k);
    const h = document.createElement('h4'); h.textContent = judul; k.appendChild(h);
    const i = document.createElement('div'); i.className = 'isi'; i.textContent = teks; k.appendChild(i);
    const a = document.createElement('div'); a.className = 'aksi'; k.appendChild(a);
    (tombol || [{label: 'OK', nilai: true}]).forEach(t => {
      const b = document.createElement('button'); b.textContent = t.label; if (t.kelas) b.className = t.kelas;
      b.onclick = () => { m.remove(); res(t.nilai); }; a.appendChild(b);
    });
    document.body.appendChild(m); const pertama = a.querySelector('button:last-child'); if (pertama) pertama.focus();
  });
}
const info = (judul, teks) => dialog(judul, teks, [{label: 'OK', nilai: true}]);
const tanya = (judul, teks, ya, tidak) => dialog(judul, teks, [{label: tidak || 'Batal', nilai: false, kelas: 'abu'}, {label: ya || 'Ya', nilai: true}]);
function kelasStatus(s) {
  s = s || '';
  if (s.startsWith('Alpa')) return 's-alpa'; if (s === 'Sakit') return 's-sakit'; if (s === 'Dinas Luar') return 's-dl';
  if (s.includes('Izin Telat') || s.includes('Izin Pulang Awal')) return 's-izint'; if (s === 'Izin') return 's-izin';
  if (s.startsWith('Telat')) return 's-telat'; if (s.startsWith('Cuti')) return 's-cuti';
  if (s.startsWith('Libur') || s.startsWith('Tidak wajib') || s === 'Belum ada data' || s === 'Cek jam masuk') return 's-netral'; return '';
}
function ambilForm(f) { const o = {}; new FormData(f).forEach((v, k) => { o[k] = v; }); f.querySelectorAll('input[type=checkbox]').forEach(c => { o[c.name] = c.checked; }); return o; }
// detak jantung: aplikasi menutup diri bila jendelanya ditutup
setInterval(() => fetch('/api/ping').catch(() => {}), 5000); fetch('/api/ping').catch(() => {});

/* ------------------------------------------------------------------ Input Harian */
if (document.getElementById('tabel-input')) {
  let kotor = false, timer = null; const KUNCI = 'draf-' + INPUT.tgl;
  const baris = () => [...document.querySelectorAll('#tabel-input tbody tr')];
  const ambil = () => baris().map(tr => ({guru_id: tr.dataset.id, jam_masuk: tr.querySelector('.jm').value, jam_pulang: tr.querySelector('.jp').value, ket: tr.querySelector('.ket').value, alasan: tr.querySelector('.alasan').value}));
  const adaIsi = () => ambil().some(b => b.jam_masuk || b.jam_pulang || b.ket || b.alasan);
  function terapkan(d) { baris().forEach(tr => { const b = d[tr.dataset.id] || {}; tr.querySelector('.jm').value = b.jam_masuk || ''; tr.querySelector('.jp').value = b.jam_pulang || ''; tr.querySelector('.ket').value = b.ket || ''; tr.querySelector('.alasan').value = b.alasan || ''; }); }
  function draf() { try { if (adaIsi()) localStorage.setItem(KUNCI, JSON.stringify(ambil())); else localStorage.removeItem(KUNCI); } catch (e) {} }
  async function pratinjau() {
    const r = await kirim('/api/preview', {tgl: INPUT.tgl, baris: ambil()});
    baris().forEach(tr => {
      const x = r.baris[tr.dataset.id]; if (!x) return; const st = tr.querySelector('.status'); st.textContent = x.status; st.className = 'status ' + kelasStatus(x.status);
      tr.querySelector('.catatan').textContent = x.catatan; tr.querySelector('.jmasuk').textContent = x.jadwal_masuk; tr.querySelector('.jpulang').textContent = x.jadwal_pulang;
      const jm = tr.querySelector('.jm'), jp = tr.querySelector('.jp');
      jm.classList.toggle('salah', x.salah_jam_masuk); jp.classList.toggle('salah', x.salah_jam_pulang);
      if (!x.salah_jam_masuk && x.jam_masuk !== null && document.activeElement !== jm) jm.value = x.jam_masuk;      // 0745 -> 07:45
      if (!x.salah_jam_pulang && x.jam_pulang !== null && document.activeElement !== jp) jp.value = x.jam_pulang;
    });
    draf();
    document.getElementById('terisi').textContent = r.terisi + ' dari ' + r.wajib + ' guru wajib hadir';
  }
  function ubah() { kotor = adaIsi(); draf(); clearTimeout(timer); timer = setTimeout(pratinjau, 200); }
  document.querySelectorAll('#tabel-input input, #tabel-input select').forEach(e => { e.addEventListener('input', ubah); e.addEventListener('change', ubah); });
  document.querySelectorAll('#tabel-input input.jam').forEach(e => {
    e.addEventListener('blur', async () => { const r = await kirim('/api/preview', {tgl: INPUT.tgl, baris: ambil()}); const x = r.baris[e.closest('tr').dataset.id]; const n = e.classList.contains('jm') ? x.jam_masuk : x.jam_pulang; if (n && !(e.classList.contains('jm') ? x.salah_jam_masuk : x.salah_jam_pulang)) e.value = n; });
    e.addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); const lst = [...document.querySelectorAll('#tabel-input input.' + (e.classList.contains('jm') ? 'jm' : 'jp'))]; const i = lst.indexOf(e); (lst[i + 1] || lst[0]).focus(); } });
  });
  window.addEventListener('beforeunload', ev => { if (kotor) { ev.preventDefault(); ev.returnValue = ''; } });
  document.getElementById('tgl').addEventListener('change', async ev => { if (kotor && !(await tanya('Ganti tanggal', 'Ada isian yang belum disimpan. Pindah tanggal dan buang isian ini?', 'Pindah'))) { ev.target.value = INPUT.tgl; return; } kotor = false; location.href = '/input?tgl=' + ev.target.value; });
  async function kosongkan(tanyaDulu) { if (tanyaDulu && adaIsi() && !(await tanya('Kosongkan form', 'Semua isian di form ini akan dikosongkan (data yang sudah tersimpan tidak berubah). Lanjutkan?', 'Kosongkan'))) return; terapkan({}); kotor = false; draf(); pratinjau(); }
  document.getElementById('b-kosong').onclick = () => kosongkan(true);
  document.getElementById('b-muat').onclick = async () => {
    if (adaIsi() && !(await tanya('Muat data tanggal', 'Form sedang berisi. Isinya akan ditimpa data yang sudah tersimpan pada tanggal ini. Lanjutkan?', 'Timpa'))) return;
    const r = await kirim('/api/muat', {tgl: INPUT.tgl}); if (!r.jumlah) { await info('Muat data tanggal', 'Belum ada data tersimpan pada tanggal ini.'); return; }
    terapkan(r.baris); kotor = true; draf(); pratinjau(); await info('Muat data tanggal', r.jumlah + ' guru dimuat. Ubah yang perlu, lalu klik Simpan.');
  };
  document.getElementById('b-hapus').onclick = async () => {
    const r = await kirim('/api/hapus_tanggal', {tgl: INPUT.tgl, konfirmasi: false}); if (!r.ok) { await info('Hapus data tanggal', r.error); return; }
    if (!r.baris) { await info('Hapus data tanggal', 'Tidak ada data tersimpan pada tanggal ini.'); return; }
    if (!(await tanya('Hapus data tanggal', 'Hapus ' + r.baris + ' baris absensi pada tanggal ' + INPUT.tglId + '?\nMenu ini tidak membuat backup otomatis. Jalankan Backup lebih dulu bila ragu.', 'Hapus'))) return;
    await kirim('/api/hapus_tanggal', {tgl: INPUT.tgl, konfirmasi: true}); await info('Selesai', r.baris + ' baris dihapus.'); location.reload();
  };
  document.getElementById('b-simpan').onclick = async () => {
    const p = await kirim('/api/simpan', {tgl: INPUT.tgl, baris: ambil(), konfirmasi: false});
    if (!p.ok) { await info('Belum bisa disimpan', p.error); return; } const r = p.ringkas;
    let t = 'Simpan absensi tanggal ' + p.tanggal + '?\nTerisi: ' + r.terisi + ' guru.\nKosong: ' + r.alpa + ' guru disimpan sebagai Alpa (kecuali yang sudah punya data tersimpan).\n' + (r.dilewati_catatan) + ' guru tidak wajib hadir / cuti / libur dilewati (tidak disimpan).';
    if (p.peringatan.length) t += '\n\nPerhatian:\n- ' + p.peringatan.join('\n- ');
    if (!(await tanya('Simpan hari ini', t, 'Simpan'))) return;
    const h = await kirim('/api/simpan', {tgl: INPUT.tgl, baris: ambil(), konfirmasi: true}); const q = h.ringkas;
    await info('Selesai', q.baru + ' baris baru, ' + q.diperbarui + ' diperbarui, ' + q.dilewati_ada + ' dilewati karena sudah ada data.');
    kotor = false; try { localStorage.removeItem(KUNCI); } catch (e) {} location.reload();
  };
  document.addEventListener('keydown', ev => { if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 's') { ev.preventDefault(); document.getElementById('b-simpan').click(); } });
  try { const d = JSON.parse(localStorage.getItem(KUNCI) || 'null'); if (d && d.some(b => b.jam_masuk || b.jam_pulang || b.ket || b.alasan)) { const m = {}; d.forEach(b => m[b.guru_id] = b); terapkan(m); kotor = true; document.getElementById('draf').style.display = 'block'; } } catch (e) {}
  document.getElementById('buang-draf').onclick = () => { terapkan({}); kotor = false; draf(); document.getElementById('draf').style.display = 'none'; pratinjau(); };
  pratinjau();
}
