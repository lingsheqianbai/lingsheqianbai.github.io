/* 主题切换：06:00-18:00 浅色，其余深色；手动点一次即记住（两站同源共用一个 key）。
   由 cache/web-redesign-20261223/theme_assets.py 生成，请勿手改。 */
(function () {
    'use strict';
    var KEY = 'lsqb-theme';
    var LIGHT = 'light', DARK = 'dark';
    var LIGHT_FROM = 6, LIGHT_TO = 18;   /* 06:00 <= h < 18:00 走浅色 */

    function readPref() {
        try { var v = window.localStorage.getItem(KEY); } catch (e) { return null; }
        return (v === LIGHT || v === DARK) ? v : null;
    }
    function writePref(v) {
        try { window.localStorage.setItem(KEY, v); } catch (e) {}
    }
    function autoTheme() {
        var h = new Date().getHours();
        return (h >= LIGHT_FROM && h < LIGHT_TO) ? LIGHT : DARK;
    }
    function currentTheme() {
        return document.documentElement.getAttribute('data-theme') === DARK ? DARK : LIGHT;
    }
    function apply(theme) {
        document.documentElement.setAttribute('data-theme', theme);
        var meta = document.querySelector('meta[name="theme-color"]');
        if (meta) meta.setAttribute('content', theme === DARK ? '#191919' : '#F4F3EF');
        var btn = document.getElementById('themeToggle');
        if (btn) {
            btn.setAttribute('aria-pressed', theme === DARK ? 'true' : 'false');
            btn.setAttribute('aria-label', theme === DARK ? '切换到浅色主题' : '切换到深色主题');
        }
    }
    function resolve() { return readPref() || autoTheme(); }

    /* 首屏立即定主题，避免闪白 */
    apply(resolve());

    var timer = null;
    function nextBoundary(now) {
        var d = new Date(now.getTime());
        if (now.getHours() < LIGHT_TO) {
            d.setHours(LIGHT_TO, 0, 5, 0);
        } else {
            d.setHours(LIGHT_FROM, 0, 5, 0);
            d.setDate(d.getDate() + 1);
        }
        return d;
    }
    function schedule() {
        if (timer) { window.clearTimeout(timer); timer = null; }
        if (readPref()) return;              /* 手动设过就不再按时间自动 */
        var delay = nextBoundary(new Date()).getTime() - new Date().getTime();
        timer = window.setTimeout(function () { apply(resolve()); schedule(); },
                                  Math.max(1000, delay + 1000));
    }

    function bind() {
        var btn = document.getElementById('themeToggle');
        if (btn && !btn.getAttribute('data-theme-bound')) {
            btn.setAttribute('data-theme-bound', '1');
            btn.addEventListener('click', function () {
                var next = currentTheme() === DARK ? LIGHT : DARK;
                writePref(next);
                apply(next);
                schedule();
            });
        }
        apply(resolve());
        schedule();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', bind);
    } else {
        bind();
    }

    /* 标签页切回来时按当前时间重新核对一次（笔记本合盖 / 跨零点） */
    document.addEventListener('visibilitychange', function () {
        if (!document.hidden) { apply(resolve()); schedule(); }
    });
    /* 兜底：每分钟核对一次时间 */
    window.setInterval(function () {
        if (!readPref() && currentTheme() !== autoTheme()) apply(autoTheme());
    }, 60000);
})();
