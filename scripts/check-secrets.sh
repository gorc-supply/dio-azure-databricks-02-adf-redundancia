#!/usr/bin/env bash
# Checagem antes de cada push: procura GUID, e-mail, domínio *.onmicrosoft.com e padrões de token
# no conteúdo STAGED (git diff --cached) e nos arquivos rastreados. Sai com erro se achar algo.
# Uso: bash scripts/check-secrets.sh
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

GUID='[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
EMAIL='[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
TENANT='[A-Za-z0-9-]+\.onmicrosoft\.com'
TOKEN='(gh[pousr]_[A-Za-z0-9]{20,}|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}|AccountKey=|SharedAccessSignature=|sig=[A-Za-z0-9%]{20,})'
# Exceções legítimas: placeholder zerado/mascarado e o e-mail genérico da atribuição de commit.
# Também liberados: IDs das funções INTERNAS do Azure (iguais em todo tenant, documentados no Microsoft Learn):
# Storage Blob Data Contributor/Reader, Key Vault Secrets User/Officer.
ALLOW='(ba92f5b4-2d11-453d-a403-e96b0029c9fe|2a2b9908-6ea1-4ae2-8e65-a410df84e7d1|4633458b-17de-408a-b874-0445c86b69e6|b86a8fe4-44ce-4948-aee5-eccb2c155cd7|00000000-0000-0000-0000-000000000000|xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx|noreply@anthropic\.com|usuario@\*\*\*\*)'

found=0
check() {
  local label="$1" pattern="$2" source="$3" hits
  hits=$(printf '%s' "$source" | grep -nEo "$pattern" | grep -vE "$ALLOW" || true)
  if [[ -n "$hits" ]]; then
    echo "ALERTA [$label]:"; echo "$hits" | sed -E 's/(.{0,6}).*/\1…(ocultado)/' | head -20
    found=1
  fi
}

staged=$(git diff --cached -U0 -- . ":!scripts/check-secrets.sh" | grep -E '^\+' | grep -vE '^\+\+\+' || true)
# grep -I ignora binários (PNGs); prints são conferidos visualmente e por OCR (tools/screenshots/verify.py)
tracked=$(git ls-files -z -- . ":!scripts/check-secrets.sh" | xargs -0 grep -Ih "" 2>/dev/null || true)

for src_name in staged tracked; do
  src="${!src_name}"
  check "$src_name/GUID" "$GUID" "$src"
  check "$src_name/e-mail" "$EMAIL" "$src"
  check "$src_name/tenant" "$TENANT" "$src"
  check "$src_name/token" "$TOKEN" "$src"
done

# Arquivos que nunca podem ser rastreados
if git ls-files | grep -iE '(PROMPT2?\.md|PROMPT-PRINTS\.md|onprem/data/out/|\.local\.json$|(^|/)\.env$)'; then
  echo "ALERTA: arquivo proibido rastreado (ver acima)"; found=1
fi

if [[ $found -eq 0 ]]; then
  echo "check-secrets: nenhum GUID, e-mail, tenant ou token encontrado. OK para push."
else
  echo "check-secrets: REPROVADO. Corrija antes do push."; exit 1
fi
