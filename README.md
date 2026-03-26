# Descarga Masiva de CFDIs SAT

Esta es una aplicación web basada en Flask que permite simular la descarga masiva de Comprobantes Fiscales Digitales por Internet (CFDIs) emitidos y recibidos desde el portal del SAT.

## Características Implementadas

- **Descarga de CFDIs Emitidos y Recibidos**: Selección de tipo de comprobante.
- **Soporte para CFDI (XML) y Metadata (JSON)**: Soporte para formato del documento.
- **Filtrado por Estado**: Opción para buscar "Todos", "Solo Vigentes" o "Solo Cancelados".
- **Validación Automática de RFC y FIEL**: Validaciones de expresión regular en el RFC y validación de llaves públicas y privadas (`.cer` y `.key`) mediante criptografía en el backend.
- **Descarga Paralela**: Uso de `ThreadPoolExecutor` de Python configurado a 3 hilos simultáneos para acelerar el proceso.
- **Sistema de Logging**: Generación de archivo `cfdi_downloader.log` con bitácoras detalladas.
- **Manejo de Errores con Sugerencias Inteligentes**: Las validaciones en backend y frontend regresan sugerencias amigables en caso de falla de lectura de FIEL o fallas de red simuladas.
- **Rango de Fechas**: Limitado a un máximo de 1 año (365 días), validado en Frontend y Backend.
- **Tabla Interactiva de Resultados**: Integración de DataTables con opciones de búsqueda, paginación e idioma español.
- **Barra de Progreso Visual**: Barra dinámica con Bootstrap y polling por AJAX (1 vez por segundo).
- **Tooltips Informativos**: Cada campo del formulario tiene un ícono `(?)` con sugerencias de ayuda.

## Estructura del Proyecto

- `app.py`: Backend en Python (Flask)
- `requirements.txt`: Dependencias de Python
- `templates/index.html`: Vista principal en HTML (Bootstrap + jQuery + DataTables + SweetAlert2)
- `static/js/main.js`: Lógica del cliente, AJAX y actualización de UI
- `downloads/`: Directorio local para guardar los archivos descargados

## Instalación y Ejecución

1. Asegúrate de tener Python 3.8+ instalado en tu entorno.
2. Instala las dependencias:
   ```bash
   pip install -r requirements.txt
   ```
3. Ejecuta el servidor de Flask:
   ```bash
   python app.py
   ```
4. Abre tu navegador y dirígete a `http://127.0.0.1:5000`.

## Uso

1. Introduce un RFC válido (ej. `XAXX010101000`).
2. Sube un archivo `.cer` y un `.key` (pueden ser de prueba, la validación buscará leerlos).
3. Introduce la contraseña de la clave privada.
4. Selecciona el rango de fechas (máximo 1 año) y los demás parámetros.
5. Inicia la descarga y observa la barra de progreso. En la tabla inferior verás los resultados de la ejecución asíncrona a 3 hilos.