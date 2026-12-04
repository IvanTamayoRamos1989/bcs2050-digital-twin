# Gemelo digital La Paz · sitio estático (Netlify)

1. Genera los datos (desde la raíz del repo, en PowerShell):
   `& $Py backend\pipeline\lapaz\web\exportar_gemelo_web.py <ruta a esta carpeta>\data`
   Crea `data/celdas.json`, `config.json`, `meta.json`, `recomendacion.pmtiles` y `edificios.pmtiles`.
2. Arrastra esta carpeta completa (con `data/`) a Netlify → Deploys.
3. Abre el sitio: en Resultados debe decir que la base v0.1 coincide con BigQuery en (casi) todas las celdas.

Escenarios: se guardan en el navegador; «Copiar enlace» comparte el escenario completo en la URL.
El sitio no tiene contraseña: los datos son públicos para quien tenga el enlace (noindex activado).
