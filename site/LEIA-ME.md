# Site da Alexandria

O catálogo em https://ludoviciphilip.github.io/Alexandria/ é gerado sozinho a cada
push na `main` (workflow `.github/workflows/site.yml`).

## Adicionar um livro

1. Coloque os arquivos (`.epub`, `.pdf`, `.docx`) na pasta do autor — crie a pasta se for autor novo.
   Arquivos do mesmo livro devem ter o mesmo nome-base (sufixos como `_final` são ignorados).
2. Dê push. Pronto: o livro aparece com título e capa tirados do EPUB (ou da 1ª página do PDF).
3. Opcional, mas recomendado: acrescente uma entrada em `site/livros.json` com título,
   título original, ano, idioma, temas e descrição. A chave é `Pasta do autor/nome-base do arquivo`.

## Ajustes

- **Capa manual:** salve como `site/capas/<id>.jpg` (o `id` aparece no endereço da ficha, `#/<id>`).
- **Unir arquivos com nomes diferentes:** dê o mesmo `"id"` às duas entradas em `livros.json`.
- **Esconder um livro:** `"oculto": true` na entrada dele.
- **Datas do autor:** bloco `_autores` em `livros.json`.

## Testar no computador

```bash
pip install pymupdf pillow
python site/gerar.py --servir    # abre em http://localhost:8000
```
