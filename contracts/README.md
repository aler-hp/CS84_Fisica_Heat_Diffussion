# Contratos del proyecto

Esta carpeta es la **fuente de verdad** de las interfaces, el modelo físico, los
formatos de entrada/salida y los criterios de validación y métricas acordados
por el equipo. Ningún integrante debe modificar unilateralmente una interfaz
pública: si necesita cambiarla, primero debe proponer y actualizar el contrato
correspondiente en este directorio.

## Contenido

| Archivo | Propósito |
|---|---|
| `input_example.json` | Ejemplo canónico de configuración individual (contrato de entrada). |
| `model_spec.md` | Convenciones físicas, unidades, regla de actualización, obstáculos, parámetros y diseño experimental. |
| `interfaces.md` | Firmas, parámetros, retornos y errores de las interfaces públicas de I1–I5. |
| `validation_spec.md` | Reglas de validación de configuraciones y criterios de verificación de I2. |
| `metrics_spec.md` | Fórmulas, unidades y criterios de aceptación de las métricas de I3. |
| `output_spec.md` | Contrato de salida: `summary.csv`, `timeseries.csv`, JSON y NPZ. |

## Reglas de cambio

1. Abrir una discusión con el equipo (o dejar constancia en el PR) antes de
   cambiar una firma pública, un nombre de columna o un significado físico.
2. Actualizar el documento de contrato y, si aplica, `input_example.json`,
   los configs, mocks, fixtures y pruebas afectadas en el mismo cambio.
3. No romper la compatibilidad de los contracts sin actualizar simultáneamente
   `contracts/README.md` (versión del formato) y `metadata.json` si cambia el
   formato de salida.
4. Las decisiones provisionales de la implementación base están marcadas como
   **provisional** o **pendiente** en los documentos y en los módulos.

## Versionado

- `schema_version = "1.0"` para configuraciones de entrada.
- `format_version = "1.0"` para el formato de resultados.
- Cualquier cambio incompatible debe incrementar la versión correspondiente.
