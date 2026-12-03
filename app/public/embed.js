/* Quick Invitations design library: put this where the designs should appear.
   <script src="https://quickinvitations.vercel.app/embed.js" data-wa="919876543210" data-name="Your Studio" async></script>
   Optional: data-cat="marriage,birthday"  data-stories="0" (no story designs) or data-stories="QIN271,QIN274" (only those)
   data-only="QIN003,QIN012"  data-accent="1f9d55" */
(function () {
  var s = document.currentScript;
  if (!s) return;
  var base = new URL(s.src).origin;
  var p = new URLSearchParams();
  ['wa', 'name', 'cat', 'stories', 'only', 'accent'].forEach(function (k) {
    var v = s.getAttribute('data-' + k);
    if (v) p.set(k, v);
  });
  var f = document.createElement('iframe');
  f.src = base + '/library.html?' + p.toString();
  f.title = 'WhatsApp invitation designs';
  f.loading = 'lazy';
  f.setAttribute('allow', 'autoplay; fullscreen; picture-in-picture');
  f.allowFullscreen = true;
  f.style.cssText = 'display:block;width:100%;border:0;height:900px;background:transparent';
  s.parentNode.insertBefore(f, s.nextSibling);
  window.addEventListener('message', function (e) {
    if (e.origin !== base || e.source !== f.contentWindow) return;
    var d = e.data;
    if (d && d.type === 'qi-library-height' && d.h > 0) f.style.height = Math.min(d.h, 20000) + 'px';
  });
})();
