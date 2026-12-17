# Validación matemática y numérica — I2

Este módulo verifica el simulador real de I1 sin modificar su núcleo ni las métricas de I3. Las pruebas de validación son independientes de las 45 ejecuciones experimentales.

## Ejecución

Desde la raíz del repositorio:

```bash
python -m pip install -e ".[dev]"
python -m pytest tests/test_validation.py -q
python -m validation.report
jupyter notebook notebooks/validation.ipynb
```

Sin instalación editable, en PowerShell se puede usar `$env:PYTHONPATH = "$PWD/src"` antes de ejecutar los comandos de Python.

## Archivos

| Archivo | Función |
|---|---|
| `verification.py` | Configuración, estabilidad, energía, límites y celdas bloqueadas. |
| `analytical.py` | Solución continua de Neumann mediante modos coseno y RMSE. |
| `convergence.py` | Refinamiento de la caja caliente y modo suave con el simulador real. |
| `scenarios.py` | Ensayos físicos por paso, barrera con control y refinamiento temporal aislado. |
| `report.py` | Generación de evidencia real, CSV, JSON y gráficas. |

Las siete funciones públicas originales conservan sus firmas. Los detalles de las claves y restricciones están en `contracts/validation_spec.md`.

## Criterios y resultados

- Estabilidad: `r <= 1/6`, con advertencia cerca del límite. Se comprueba también el rechazo del constructor real.
- Energía: suma de temperaturas libres constante dentro de `1e-8 + 1e-10 * abs(suma_inicial)`; es proporcional a la energía térmica para celdas del mismo volumen, densidad y calor específico. No se expresa en joules.
- Principio del máximo: temperaturas libres entre los extremos iniciales con tolerancia `1e-9 °C`.
- Aislamiento: cambio de celdas bloqueadas, cambio en regiones separadas e influencia del valor almacenado en barreras con tolerancia `1e-12 °C`; control sin barrera con cambio superior a `1e-6 °C`.
- Convergencia: órdenes cercanos a 2 al refinar dx y dt proporcionalmente a dx²; cerca de 1 al refinar dt a dx fijo frente a la solución semidiscreta.

`results/validation/summary.json` registra los parámetros, resultados y estado global. El informe de apoyo para incorporar al documento científico está en `results/validation/Informe_I2.md`. Las pruebas utilizan casos controlados y no demuestran exactitud frente a mediciones de laboratorio.
