# Entrega I2 — integración

Se completaron las siete interfaces de validación del contrato. Los archivos de I1 e I3 permanecen idénticos al ZIP recibido. El cambio en `tests/test_integration.py` retira únicamente la obligación obsoleta de mantener las pruebas de I2 como xfail; se conserva la correspondiente a I5. `.gitignore` permite versionar las evidencias de I2.

**Para usar el proyecto completo:** descomprimir, entrar a la raíz y ejecutar:

```powershell
python -m pip install -e ".[dev]"
python -m pytest tests/test_validation.py -q
python -m validation.report
```

Abrir `notebooks/validation.ipynb` y ejecutar todas las celdas para ver las tablas y gráficas. El informe listo para integrar se encuentra en `results/validation/Informe_I2.md`.

**Para incorporar solo I2 a otro repositorio:** extraer el ZIP de aporte sobre una copia del repositorio base recibido; revisar antes los cambios compartidos (`README.md`, `.gitignore`, `contracts/`, `tests/test_integration.py`) si los demás integrantes los editaron entretanto. No se realizó ningún commit remoto.

**Verificación efectuada:** 21 pruebas de I2; 65 pruebas conjuntas I1/I2/I3, todas aprobadas. El notebook se ejecutó íntegramente con nbclient. La suite general sin la regeneración de fixtures sintéticos obtuvo 94 aprobadas, 3 xfail esperados de I5 y 1 fallo por una comprobación de encabezados del notebook de I3 (el test exige el texto `introducci`, que no aparece en el notebook original). No se alteró ese notebook. La regeneración completa de fixtures no se esperó hasta terminar, pues es ajena a I2; no se afirma que toda la suite general esté aprobada.

Los resultados provienen del simulador real, no de las 45 ejecuciones experimentales ni de los mocks. Los valores de error pueden variar levemente con la plataforma por redondeo.
