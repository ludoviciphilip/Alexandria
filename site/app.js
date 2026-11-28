(() => {
  "use strict";

  const $ = (s, el = document) => el.querySelector(s);
  const acervo = $("#acervo");
  const busca = $("#busca");
  const filtros = $("#filtros");
  const ficha = $("#ficha");
  const fichaCorpo = $("#ficha-corpo");

  let livros = [];
  let autores = {};
  let autorAtivo = null;

  const norm = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

  const ICONE = {
    baixar: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4.5-4.5M12 15l4.5-4.5M5 19.5h14"/></svg>',
    ler: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 5.5c3-1 5.8-.6 8.5 1.3 2.7-1.9 5.5-2.3 8.5-1.3v13c-3-1-5.8-.6-8.5 1.3-2.7-1.9-5.5-2.3-8.5-1.3z"/><path d="M12 6.8v13"/></svg>',
  };
  const DESCR_FORMATO = { EPUB: "celular e leitores digitais", PDF: "imprimir ou ler no computador", DOCX: "texto editável" };

  function capaHTML(l, carregamento = "lazy") {
    if (l.capa) {
      return `<div class="capa"><img src="${esc(l.capa)}" alt="" loading="${carregamento}" decoding="async"></div>`;
    }
    return `<div class="capa capa--tipografica" aria-hidden="true"><strong>${esc(l.titulo)}</strong><span>${esc(l.autor)}</span></div>`;
  }

  function textoBusca(l) {
    return norm([l.titulo, l.subtitulo, l.autor, l.original, l.ano, l.descricao, ...(l.temas || [])].join(" "));
  }

  // ------------------------------------------------------------ renderização
  function render() {
    const termos = norm(busca.value).split(/\s+/).filter(Boolean);
    const visiveis = livros.filter((l) =>
      (!autorAtivo || l.autor === autorAtivo) && termos.every((t) => l._busca.includes(t))
    );

    if (!visiveis.length) {
      acervo.innerHTML = `<p class="vazio">Nenhum livro encontrado para “${esc(busca.value)}”. <button type="button" data-limpar>Limpar a busca</button></p>`;
      return;
    }

    const porAutor = new Map();
    for (const l of visiveis) {
      if (!porAutor.has(l.autor)) porAutor.set(l.autor, []);
      porAutor.get(l.autor).push(l);
    }

    acervo.innerHTML = '<div class="grade">' + [...porAutor].map(([autor, lista]) => {
      const vida = autores[autor]?.vida;
      return `
      <section class="estante${lista.length === 1 ? " estante--unica" : ""}" style="--n:${lista.length}" aria-labelledby="est-${esc(lista[0].id)}">
        <header class="estante__cabeca">
          <h2 class="estante__autor" id="est-${esc(lista[0].id)}">${esc(autor)}</h2>
          <span class="estante__qtd">${[vida, lista.length > 1 && plural(lista.length, "livro", "livros")].filter(Boolean).map(esc).join(" · ")}</span>
        </header>
        <ul class="livros">
          ${lista.map((l) => `
          <li>
            <a class="livro" href="#/${esc(l.id)}" data-livro="${esc(l.id)}">
              ${capaHTML(l)}
              <h3 class="livro__titulo">${esc(l.titulo)}${l.subtitulo ? `<span class="livro__sub">${esc(l.subtitulo)}</span>` : ""}</h3>
              <p class="livro__meta">${[l.ano, l.paginas && `${l.paginas} págs.`].filter(Boolean).join(" · ")}</p>
              <div class="selos" aria-label="Formatos disponíveis">${l.downloads.map((d) => `<span class="selo">${d.formato}</span>`).join("")}</div>
            </a>
          </li>`).join("")}
        </ul>
      </section>`;
    }).join("") + "</div>";
  }

  function renderFiltros() {
    const nomes = [...new Set(livros.map((l) => l.autor))];
    filtros.innerHTML =
      `<button class="filtro" type="button" data-autor="" aria-pressed="${!autorAtivo}">Todos</button>` +
      nomes.map((n) => `<button class="filtro" type="button" data-autor="${esc(n)}" aria-pressed="${autorAtivo === n}">${esc(n)}</button>`).join("");
  }

  function renderContagem() {
    const nAut = new Set(livros.map((l) => l.autor)).size;
    const nArq = livros.reduce((s, l) => s + l.downloads.length, 0);
    $("#contagem").innerHTML = `<b>${plural(livros.length, "livro", "livros")}</b> de <b>${plural(nAut, "autor", "autores")}</b> · ${nArq} arquivos para baixar, grátis e sem cadastro`;
  }

  // ------------------------------------------------------------ ficha
  function abrirFicha(id) {
    const l = livros.find((x) => x.id === id);
    if (!l) return;
    const original = l.original
      ? `<p class="ficha__original">Título original: <i>${esc(l.original)}</i>${l.ano ? ` (${l.ano})` : ""}${l.idioma_original ? ` · traduzido do ${esc(l.idioma_original)}` : ""}</p>`
      : (l.ano || l.edicao) ? `<p class="ficha__original">${[l.ano, l.edicao].filter(Boolean).map(esc).join(" · ")}</p>` : "";

    const pdf = l.downloads.find((d) => d.formato === "PDF");
    const botoes = l.downloads.map((d, i) => `
      <a class="botao${i === 0 ? " botao--principal" : ""}" href="${d.url}" download="${esc(d.arquivo)}">
        ${ICONE.baixar}<span>Baixar ${d.formato}<small>${d.tamanho} · ${DESCR_FORMATO[d.formato] || ""}</small></span>
      </a>`).join("") + (pdf ? `
      <a class="botao" href="${pdf.url}" target="_blank" rel="noopener">
        ${ICONE.ler}<span>Ler no navegador<small>abre o PDF numa nova aba</small></span>
      </a>` : "");

    fichaCorpo.innerHTML = `
      <div class="ficha__capa">${capaHTML(l, "eager")}</div>
      <div>
        <p class="ficha__autor">${esc(l.autor)}</p>
        <h2 id="ficha-titulo">${esc(l.titulo)}</h2>
        ${l.subtitulo ? `<p class="ficha__sub">${esc(l.subtitulo)}</p>` : ""}
        ${original}
        ${l.descricao ? `<p class="ficha__desc">${esc(l.descricao)}</p>` : ""}
        ${l.temas?.length ? `<ul class="temas" aria-label="Temas">${l.temas.map((t) => `<li><button type="button" data-tema="${esc(t)}">${esc(t)}</button></li>`).join("")}</ul>` : ""}
        <div class="baixar">
          <h3>Baixar</h3>
          <div class="botoes">${botoes}</div>
          <p class="ficha__extra">${l.paginas ? `${l.paginas} páginas na edição em PDF · ` : ""}<a href="${l.repo}">arquivos no GitHub</a></p>
        </div>
      </div>`;
    document.title = `${l.titulo} — Alexandria`;
    if (!ficha.open) ficha.showModal();
    ficha.scrollTop = 0;
  }

  function fecharFicha() {
    if (ficha.open) ficha.close();
  }

  ficha.addEventListener("close", () => {
    document.title = "Alexandria — biblioteca livre em português";
    if (location.hash.startsWith("#/")) history.pushState(null, "", location.pathname + location.search);
  });
  ficha.addEventListener("click", (e) => {
    if (e.target === ficha || e.target.closest("[data-fechar]")) fecharFicha();
    const tema = e.target.closest("[data-tema]");
    if (tema) {
      fecharFicha();
      autorAtivo = null;
      busca.value = tema.dataset.tema;
      renderFiltros();
      render();
      acervo.focus({ preventScroll: true });
      $("#barra").scrollIntoView({ behavior: "smooth" });
    }
  });

  function rotear() {
    const m = location.hash.match(/^#\/(.+)$/);
    if (m) abrirFicha(decodeURIComponent(m[1]));
    else fecharFicha();
  }
  window.addEventListener("hashchange", rotear);
  window.addEventListener("popstate", rotear);

  // ------------------------------------------------------------ eventos
  filtros.addEventListener("click", (e) => {
    const b = e.target.closest("[data-autor]");
    if (!b) return;
    autorAtivo = b.dataset.autor || null;
    renderFiltros();
    render();
  });
  busca.addEventListener("input", render);
  acervo.addEventListener("click", (e) => {
    if (e.target.closest("[data-limpar]")) {
      busca.value = "";
      autorAtivo = null;
      renderFiltros();
      render();
      busca.focus();
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && document.activeElement !== busca && !ficha.open) {
      e.preventDefault();
      busca.focus();
    } else if (e.key === "Escape" && document.activeElement === busca && busca.value) {
      busca.value = "";
      render();
    }
  });

  // ------------------------------------------------------------ carga
  fetch("catalogo.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((dados) => {
      livros = dados.livros.map((l) => ({ ...l, _busca: textoBusca(l) }));
      autores = dados.autores || {};
      renderContagem();
      renderFiltros();
      render();
      rotear();
    })
    .catch(() => {
      acervo.innerHTML = '<p class="vazio">Não foi possível carregar o catálogo. Os livros continuam disponíveis <a href="https://github.com/ludoviciphilip/Alexandria">no repositório do GitHub</a>.</p>';
    });
})();
