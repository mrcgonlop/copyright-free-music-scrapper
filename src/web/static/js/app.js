const audioPlayer = document.getElementById("audio-player");
const nowPlaying = document.getElementById("now-playing");
const trackCounter = document.getElementById("track-counter");
const tracksBody = document.getElementById("tracks-body");
const searchInput = document.getElementById("search-input");
const searchBtn = document.getElementById("search-btn");
const genreFilter = document.getElementById("genre-filter");
const moodFilter = document.getElementById("mood-filter");
const downloadedFilter = document.getElementById("downloaded-filter");
const scrapeBtn = document.getElementById("scrape-btn");
const downloadSelectedBtn = document.getElementById("download-selected-btn");
const selectAllBtn = document.getElementById("select-all-btn");
const checkAll = document.getElementById("check-all");
const pagination = document.getElementById("pagination");
const statusBar = document.getElementById("status-bar");
const btnPrev = document.getElementById("btn-prev");
const btnNext = document.getElementById("btn-next");

let currentPage = 1;
let selectedIds = new Set();

// Playlist state
let playlist = [];
let playlistIndex = -1;

// Format seconds to MM:SS
function formatDuration(seconds) {
    if (!seconds) return "--:--";
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${m}:${s.toString().padStart(2, "0")}`;
}

// Show status message
function showStatus(msg, isError = false) {
    statusBar.textContent = msg;
    statusBar.style.borderColor = isError ? "#f85149" : "#30363d";
    statusBar.classList.remove("hidden");
    if (!isError) {
        setTimeout(() => statusBar.classList.add("hidden"), 5000);
    }
}

// --- Playlist / continuous playback ---

function playByIndex(index) {
    if (index < 0 || index >= playlist.length) return;
    playlistIndex = index;
    const track = playlist[index];

    nowPlaying.textContent = track.title;
    trackCounter.textContent = `${index + 1} / ${playlist.length}`;

    // Highlight the playing row
    document.querySelectorAll("tr.playing").forEach((r) => r.classList.remove("playing"));
    const row = document.querySelector(`tr[data-id="${track.id}"]`);
    if (row) {
        row.classList.add("playing");
        row.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    updatePlayerButtons();

    // Set source and play - handle the Promise properly
    audioPlayer.src = track.url;
    audioPlayer.load();
    const playPromise = audioPlayer.play();
    if (playPromise !== undefined) {
        playPromise.catch((err) => {
            console.warn("Playback failed:", err.message, "- trying next track");
            // If this track fails to play, skip to the next one after a short delay
            if (playlistIndex < playlist.length - 1) {
                setTimeout(() => playByIndex(playlistIndex + 1), 500);
            }
        });
    }
}

function playNext() {
    if (playlistIndex < playlist.length - 1) {
        playByIndex(playlistIndex + 1);
    }
}

function playPrev() {
    if (audioPlayer.currentTime > 3) {
        audioPlayer.currentTime = 0;
        audioPlayer.play();
    } else if (playlistIndex > 0) {
        playByIndex(playlistIndex - 1);
    }
}

function updatePlayerButtons() {
    btnPrev.disabled = playlistIndex <= 0;
    btnNext.disabled = playlistIndex >= playlist.length - 1;
}

// Auto-advance when a track ends
audioPlayer.addEventListener("ended", () => {
    playNext();
});

// Skip to next track if current one fails to load
audioPlayer.addEventListener("error", () => {
    console.warn("Audio error on track", playlistIndex, "- skipping");
    if (playlistIndex >= 0 && playlistIndex < playlist.length - 1) {
        setTimeout(() => playNext(), 500);
    }
});

btnPrev.addEventListener("click", playPrev);
btnNext.addEventListener("click", playNext);

// Keyboard shortcuts (when not typing in an input)
document.addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return;

    if (e.key === "ArrowRight" || e.key === "n" || e.key === "N") {
        e.preventDefault();
        playNext();
    } else if (e.key === "ArrowLeft" || e.key === "p" || e.key === "P") {
        e.preventDefault();
        playPrev();
    } else if (e.key === " ") {
        e.preventDefault();
        if (audioPlayer.paused) audioPlayer.play();
        else audioPlayer.pause();
    }
});

// --- Filters ---

async function loadFilters() {
    try {
        const [genres, moods] = await Promise.all([
            fetch("/api/genres").then((r) => r.json()),
            fetch("/api/moods").then((r) => r.json()),
        ]);

        genreFilter.length = 1;
        moodFilter.length = 1;

        genres.forEach((g) => {
            const opt = document.createElement("option");
            opt.value = g.name;
            opt.textContent = `${g.name} (${g.count})`;
            genreFilter.appendChild(opt);
        });

        moods.forEach((m) => {
            const opt = document.createElement("option");
            opt.value = m.name;
            opt.textContent = `${m.name} (${m.count})`;
            moodFilter.appendChild(opt);
        });
    } catch (e) {
        console.error("Failed to load filters:", e);
    }
}

// --- Tracks ---

async function loadTracks(page = 1) {
    currentPage = page;
    const params = new URLSearchParams();
    params.set("page", page);

    const q = searchInput.value.trim();
    if (q) params.set("q", q);
    if (genreFilter.value) params.set("genre", genreFilter.value);
    if (moodFilter.value) params.set("mood", moodFilter.value);
    if (downloadedFilter.checked) params.set("downloaded", "true");

    try {
        const res = await fetch(`/api/tracks?${params}`);
        const data = await res.json();
        renderTracks(data.tracks);
        renderPagination(data.page, data.pages, data.total);
    } catch (e) {
        showStatus("Failed to load tracks: " + e.message, true);
    }
}

function renderTracks(tracks) {
    tracksBody.innerHTML = "";

    // Build playlist - all audio goes through our proxy for reliable same-origin playback
    playlist = tracks.map((t) => {
        return { id: t.id, url: `/api/download/stream/${t.id}`, title: `${t.artist} - ${t.title}` };
    });
    playlistIndex = -1;
    trackCounter.textContent = "";
    updatePlayerButtons();

    tracks.forEach((t, i) => {
        const tr = document.createElement("tr");
        tr.dataset.id = t.id;

        const checked = selectedIds.has(t.id) ? "checked" : "";
        const statusClass = t.is_downloaded ? "status-downloaded" : "status-pending";
        const statusText = t.is_downloaded ? "Downloaded" : "Pending";

        tr.innerHTML = `
            <td><input type="checkbox" class="track-check" data-id="${t.id}" ${checked} /></td>
            <td><button class="btn-play" data-index="${i}">&#9654;</button></td>
            <td><strong>${t.title}</strong></td>
            <td>${t.artist}</td>
            <td>${t.genre}</td>
            <td>${t.mood}</td>
            <td>${t.bpm || "-"}</td>
            <td>${formatDuration(t.duration_seconds)}</td>
            <td><span class="${statusClass} status-badge">${statusText}</span></td>
            <td>
                ${!t.is_downloaded ? `<button class="btn-small btn-secondary btn-download" data-id="${t.id}">Download</button>` : ""}
            </td>
        `;
        tracksBody.appendChild(tr);
    });

    // Play buttons use playlist index
    document.querySelectorAll(".btn-play").forEach((btn) => {
        btn.addEventListener("click", () => {
            playByIndex(parseInt(btn.dataset.index));
        });
    });

    // Checkboxes
    document.querySelectorAll(".track-check").forEach((cb) => {
        cb.addEventListener("change", () => {
            const id = parseInt(cb.dataset.id);
            if (cb.checked) selectedIds.add(id);
            else selectedIds.delete(id);
            updateDownloadBtn();
        });
    });

    // Download buttons
    document.querySelectorAll(".btn-download").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const id = btn.dataset.id;
            btn.disabled = true;
            btn.textContent = "...";
            try {
                const res = await fetch(`/api/download/track/${id}`, { method: "POST" });
                const data = await res.json();
                if (res.ok) {
                    showStatus(`Downloaded track successfully.`);
                    loadTracks(currentPage);
                } else {
                    showStatus(data.detail || "Download failed", true);
                }
            } catch (e) {
                showStatus("Download error: " + e.message, true);
            }
        });
    });
}

function updateDownloadBtn() {
    downloadSelectedBtn.disabled = selectedIds.size === 0;
    downloadSelectedBtn.textContent =
        selectedIds.size > 0 ? `Download (${selectedIds.size})` : "Download Selected";
}

// --- Pagination ---

function renderPagination(current, total, totalTracks) {
    pagination.innerHTML = "";
    if (total <= 1) return;

    const info = document.createElement("span");
    info.style.color = "#8b949e";
    info.style.alignSelf = "center";
    info.textContent = `${totalTracks} tracks`;
    pagination.appendChild(info);

    for (let i = 1; i <= total; i++) {
        if (total > 10 && i > 3 && i < total - 2 && Math.abs(i - current) > 1) {
            if (i === 4 || i === total - 3) {
                const dots = document.createElement("span");
                dots.textContent = "...";
                dots.style.color = "#8b949e";
                pagination.appendChild(dots);
            }
            continue;
        }
        const btn = document.createElement("button");
        btn.textContent = i;
        btn.className = i === current ? "btn-secondary active" : "btn-secondary";
        btn.addEventListener("click", () => loadTracks(i));
        pagination.appendChild(btn);
    }
}

// --- Event listeners ---

searchBtn.addEventListener("click", () => loadTracks(1));
searchInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") loadTracks(1);
});
genreFilter.addEventListener("change", () => loadTracks(1));
moodFilter.addEventListener("change", () => loadTracks(1));
downloadedFilter.addEventListener("change", () => loadTracks(1));

checkAll.addEventListener("change", () => {
    const checked = checkAll.checked;
    document.querySelectorAll(".track-check").forEach((cb) => {
        cb.checked = checked;
        const id = parseInt(cb.dataset.id);
        if (checked) selectedIds.add(id);
        else selectedIds.delete(id);
    });
    updateDownloadBtn();
});

selectAllBtn.addEventListener("click", () => {
    checkAll.checked = !checkAll.checked;
    checkAll.dispatchEvent(new Event("change"));
});

scrapeBtn.addEventListener("click", async () => {
    scrapeBtn.disabled = true;
    scrapeBtn.textContent = "Scraping...";
    showStatus("Scraping in progress...");
    try {
        const res = await fetch("/api/scraper/run", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ source: "all" }),
        });
        const data = await res.json();
        const summary = data.results
            .map((r) => `${r.source}: ${r.new} new / ${r.found} total`)
            .join(", ");
        showStatus(`Scrape complete: ${summary}`);
        loadFilters();
        loadTracks(1);
    } catch (e) {
        showStatus("Scrape failed: " + e.message, true);
    } finally {
        scrapeBtn.disabled = false;
        scrapeBtn.textContent = "Scrape New Tracks";
    }
});

downloadSelectedBtn.addEventListener("click", async () => {
    if (selectedIds.size === 0) return;
    downloadSelectedBtn.disabled = true;
    showStatus(`Downloading ${selectedIds.size} track(s)...`);
    try {
        const res = await fetch("/api/download/batch", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ track_ids: Array.from(selectedIds) }),
        });
        const data = await res.json();
        showStatus(`Downloaded ${data.downloaded} track(s).`);
        selectedIds.clear();
        loadTracks(currentPage);
    } catch (e) {
        showStatus("Batch download failed: " + e.message, true);
    } finally {
        updateDownloadBtn();
    }
});

// Initial load
loadFilters();
loadTracks(1);
