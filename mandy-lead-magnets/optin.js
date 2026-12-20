document.getElementById("yr").textContent = new Date().getFullYear();

// Submit to Kit in the background, then send people to the thank-you page
// with their URL parameters (trakyo_id, utm_*) carried forward.
(function () {
  var form = document.getElementById("optin");
  if (!form) return;
  var err = document.getElementById("err");
  var THANKS = window.location.origin + "/thanks/";

  function next() {
    return window.hidForward ? window.hidForward(THANKS) : THANKS + window.location.search;
  }

  form.addEventListener("submit", function (e) {
    if (!window.fetch || !window.FormData) return; // fall back to a normal post
    e.preventDefault();
    err.style.display = "none";
    var btn = form.querySelector("button");
    btn.disabled = true;
    btn.textContent = "Sending...";
    fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: { Accept: "application/json" }
    }).then(function (res) {
      if (!res.ok) throw new Error("Kit " + res.status);
      window.location.href = next();
    }).catch(function () {
      // If the background request is blocked, post the form normally so the
      // subscription still goes through (Kit then handles the redirect).
      HTMLFormElement.prototype.submit.call(form);
    });
  });
})();
