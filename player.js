// Shared music player for all six pages.
// Loaded with <script src="player.js"></script>; self-initialises on DOMContentLoaded.
(function () {
    'use strict';

    var STORAGE_KEY = 'qb_audio_state';
    var SAVE_INTERVAL_MS = 2000;
    var ICON_PLAY = '▶️';
    var ICON_PAUSE = '⏸️';

    var playlist = [
        { title: "Morning BGM", url: "music/morning.mp3" },
        { title: "Night BGM", url: "music/night.mp3" }
    ];

    var audio = document.getElementById('audioPlayer');
    var vinyl = document.getElementById('vinylDisc');
    var playPauseBtn = document.getElementById('playPauseBtn');
    var prevBtn = document.getElementById('prevBtn');
    var nextBtn = document.getElementById('nextBtn');
    var songTitleSpan = document.getElementById('songTitle');

    if (!audio || !vinyl || !playPauseBtn || !prevBtn || !nextBtn || !songTitleSpan) return;

    // Pages whose player lives in a hidden .sheet must not restore or start audio.
    var playerSheet = playPauseBtn.closest ? playPauseBtn.closest('.sheet') : null;
    if (playerSheet && playerSheet.hidden) return;

    var currentTrack = 0;
    var lastSaveAt = 0;
    var pageHiding = false;

    function saveState() {
        if (!audio.src) return; // nothing has been loaded yet; do not create a restore state
        try {
            sessionStorage.setItem(STORAGE_KEY, JSON.stringify({
                index: currentTrack,
                time: audio.currentTime,
                paused: audio.paused
            }));
        } catch (err) {
            // sessionStorage may be unavailable; playback must still work
        }
    }

    function loadTrack(index) {
        var wasPlaying = !audio.paused; // AUDIO-01: capture BEFORE changing src (a new source resets paused)
        currentTrack = index % playlist.length;
        var track = playlist[currentTrack];
        audio.src = track.url; // AUDIO-01b: assigning src starts loading; an explicit load() here would abort play() below
        songTitleSpan.textContent = track.title;
        if (wasPlaying) {
            audio.play().then(function () {
                vinyl.classList.add('playing');
                playPauseBtn.textContent = ICON_PAUSE;
            }).catch(function (err) {
                console.warn('Audio playback failed:', err); // AUDIO-01b: never swallow play() rejections
                vinyl.classList.remove('playing');
                playPauseBtn.textContent = ICON_PLAY;
            });
        } else {
            playPauseBtn.textContent = ICON_PLAY;
            vinyl.classList.remove('playing');
        }
    }

    playPauseBtn.addEventListener('click', function () {
        if (audio.paused) {
            if (!audio.src) loadTrack(currentTrack); // PERF-02: lazy-load src on first play
            audio.play().then(function () {
                vinyl.classList.add('playing');
                playPauseBtn.textContent = ICON_PAUSE;
            }).catch(function (err) {
                console.warn('Audio playback failed:', err); // AUDIO-01b: surface blocked/failed playback
            });
        } else {
            audio.pause();
            vinyl.classList.remove('playing');
            playPauseBtn.textContent = ICON_PLAY;
        }
    });

    // Optional ribbon vinyl icon (pages with the new shell): a plain click toggles playback.
    var vinylBtn = document.getElementById('vinylBtn');
    if (vinylBtn) vinylBtn.addEventListener('click', function () { playPauseBtn.click(); });

    prevBtn.addEventListener('click', function () {
        loadTrack(currentTrack - 1 + playlist.length);
    });

    nextBtn.addEventListener('click', function () {
        loadTrack(currentTrack + 1);
    });

    // AUDIO-02: persist playback position across pages.
    audio.addEventListener('pause', function () {
        if (!pageHiding) saveState();
    });

    audio.addEventListener('timeupdate', function () {
        if (pageHiding) return;
        var now = Date.now();
        if (now - lastSaveAt >= SAVE_INTERVAL_MS) {
            lastSaveAt = now;
            saveState();
        }
    });

    window.addEventListener('pagehide', function () {
        saveState();
        pageHiding = true;
    });

    window.addEventListener('pageshow', function () {
        pageHiding = false;
    });

    function readSavedState() {
        var raw;
        try {
            raw = sessionStorage.getItem(STORAGE_KEY);
        } catch (err) {
            return null;
        }
        if (!raw) return null;

        var state;
        try {
            state = JSON.parse(raw);
        } catch (err) {
            return null;
        }

        if (!state || typeof state !== 'object') return null;
        if (typeof state.index !== 'number' || !isFinite(state.index) ||
            Math.floor(state.index) !== state.index ||
            state.index < 0 || state.index >= playlist.length) return null;
        if (typeof state.time !== 'number' || !isFinite(state.time) || state.time < 0) return null;
        if (typeof state.paused !== 'boolean') return null;
        return state;
    }

    function applyRestoredTime(state) {
        function setTime() {
            audio.removeEventListener('loadedmetadata', setTime);
            var time = state.time;
            var duration = audio.duration;
            if (isFinite(duration) && time > duration) time = duration;
            audio.currentTime = time;
        }
        if (audio.readyState >= 1) {
            setTime();
        } else {
            audio.addEventListener('loadedmetadata', setTime);
        }
    }

    function initPlayer() {
        var state = readSavedState();

        if (!state) {
            // No saved state: today's behaviour. Show the first title only; fetch nothing.
            songTitleSpan.textContent = playlist[currentTrack].title;
            playPauseBtn.textContent = ICON_PLAY;
            vinyl.classList.remove('playing');
            return;
        }

        currentTrack = state.index;
        songTitleSpan.textContent = playlist[currentTrack].title;

        // Raise preload at runtime only for a restored session so loadedmetadata fires
        // without an explicit load(). The markup attribute stays preload="none".
        audio.preload = 'metadata';
        audio.src = playlist[currentTrack].url; // AUDIO-01b: assigning src starts loading; no explicit load()
        applyRestoredTime(state);

        vinyl.classList.remove('playing');
        playPauseBtn.textContent = state.paused ? ICON_PLAY : ICON_PAUSE;

        // AUDIO-02: try to resume; on browsers that block autoplay, fall back to the play icon.
        if (!state.paused) {
            audio.play().then(function () {
                vinyl.classList.add('playing');
                playPauseBtn.textContent = ICON_PAUSE;
            }).catch(function (err) {
                console.warn('Audio resume blocked; tap play to resume:', err);
                vinyl.classList.remove('playing');
                playPauseBtn.textContent = ICON_PLAY;
            });
        }
    }

    document.addEventListener('DOMContentLoaded', initPlayer);
})();
