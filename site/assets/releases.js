// GitHub Releases API から最新リリースと過去リリースを表示する。
// タグpushでReleaseが作られれば、ページを再デプロイしなくても
// 次に開いたときに最新版が表示される（API取得のため）。
// APIが使えない場合（レート制限・オフライン等）は、HTML側の
// 静的なReleasesリンクがそのまま導線になる。
(function () {
  "use strict";
  var REPO = "pekokana/StableStart";
  var API = "https://api.github.com/repos/" + REPO + "/releases";

  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  function fmtDate(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    return d.getFullYear() + "-" +
      String(d.getMonth() + 1).padStart(2, "0") + "-" +
      String(d.getDate()).padStart(2, "0");
  }
  function zipAsset(rel) {
    var assets = rel.assets || [];
    for (var i = 0; i < assets.length; i++) {
      if (assets[i].name === "StableStart-windows.zip") return assets[i];
    }
    return assets.length ? assets[0] : null;
  }
  function renderRelease(box, rel, latest) {
    box.textContent = "";
    var div = el("div", null, "release");
    var title = el("h3", (latest ? "最新版 " : "") +
      (rel.name || rel.tag_name));
    div.appendChild(title);
    div.appendChild(el("p",
      "バージョン: " + rel.tag_name +
      (rel.published_at ? " ／ 公開日: " + fmtDate(rel.published_at) : ""),
      "muted"));
    var asset = zipAsset(rel);
    if (asset) {
      var a = el("a", asset.name + " をダウンロード", "btn");
      a.href = asset.browser_download_url;
      div.appendChild(a);
      if (asset.size) {
        div.appendChild(el("span",
          "（約" + Math.max(1, Math.round(asset.size / 1048576)) + " MB）",
          "muted"));
      }
    }
    var page = el("a", "Releaseページで見る", "btn sub");
    page.href = rel.html_url;
    div.appendChild(page);
    box.appendChild(div);
  }

  var latestBox = document.getElementById("latest-release");
  var listBox = document.getElementById("release-list");
  if (!latestBox && !listBox) return;

  fetch(API + "?per_page=10", {
    headers: { "Accept": "application/vnd.github+json" }
  }).then(function (r) {
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }).then(function (rels) {
    rels = rels.filter(function (r) { return !r.draft; });
    if (!rels.length) throw new Error("no releases");
    if (latestBox) renderRelease(latestBox, rels[0], true);
    if (listBox) {
      listBox.textContent = "";
      rels.forEach(function (rel, i) {
        var holder = el("div");
        renderRelease(holder, rel, i === 0);
        listBox.appendChild(holder);
      });
    }
  }).catch(function () {
    var msg = "リリース情報を自動取得できませんでした。" +
      "下のGitHub Releasesリンクから最新版を取得してください。";
    if (latestBox) latestBox.textContent = msg;
    if (listBox) listBox.textContent = msg;
  });
})();
