# Entrega

## Conformación automática de PR

Los cambios entran por pull request contra `main`, con commit de merge atado a la cabeza auditada. Los abre, fusiona y cierra el agente que conduce la unidad, por el conocimiento `Conformacion-Pull-Request-Automatico` (§3.1 a §3.4).

| Campo | Valor |
|---|---|
| Fecha de la decisión | 2026-10-25 |
| Decidió | el PO: aplicar siempre, para conformar los pull requests, el conocimiento de la base de conocimientos privada (`Knowledges/Knowledge-Conformacion-Pull-Request-Automatico.md`) |
| Techo de espera de la guarda | 30 min |
| Intervalo de relectura | 30 s |
| Excepción | Si hay un cuestionamiento particular sobre la unidad, se para y se hace manual. También vuelven al humano las reservas del conocimiento (§3.4): una decisión que no es del agente, un efecto no medido, un cambio irreversible no verificado, una guarda que no pasa o un cambio en los controles de este repositorio sin revisión de alguien distinto del autor |
| Revocación | Por unidad, sin derogarla |
| Controles | `.github/workflows/verificar.yml` corre `tools/verificar.py` y su `--autotest` en cada pull request y en `main` (runner alojado) |
| Asentada | 2026-12-10, por pedido del PO |
