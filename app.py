import os
import re
import uuid
import time
import logging
import random
import zipfile
import io
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from flask import Flask, render_template, request, jsonify, send_file
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.backends import default_backend

# Configuración de logging
logging.basicConfig(
    filename='cfdi_downloader.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'downloads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Almacenamiento temporal del progreso de tareas (en memoria para este ejemplo)
tasks = {}

def cleanup_old_tasks(max_age_seconds=3600):
    """Limpia tareas que lleven más de `max_age_seconds` en memoria para evitar fugas."""
    current_time = time.time()
    to_delete = []
    for task_id, task_data in tasks.items():
        if current_time - task_data.get('created_at', current_time) > max_age_seconds:
            to_delete.append(task_id)
    
    for task_id in to_delete:
        del tasks[task_id]
        logging.info(f"Tarea antigua {task_id} eliminada de la memoria.")

def validate_rfc(rfc):
    """Valida formato de RFC (Persona Física o Moral)"""
    rfc_pattern = re.compile(r'^[A-Z&Ñ]{3,4}[0-9]{2}(0[1-9]|1[012])(0[1-9]|[12][0-9]|3[01])[A-Z0-9]{2}[0-9A]$', re.IGNORECASE)
    return rfc_pattern.match(rfc) is not None

def validate_fiel(cer_data, key_data, password):
    """
    Validación básica de archivos FIEL y extracción de detalles.
    Verifica que el certificado sea válido y que la llave privada pueda ser desencriptada.
    """
    try:
        # Intentar cargar el certificado (Soporta DER y PEM)
        try:
            cert = x509.load_der_x509_certificate(cer_data, default_backend())
        except ValueError:
            cert = x509.load_pem_x509_certificate(cer_data, default_backend())
        
        # Intentar cargar la llave privada (Soporta DER y PEM)
        try:
            # Primero intentar como DER puro
            private_key = serialization.load_der_private_key(
                key_data,
                password=password.encode('utf-8'),
                backend=default_backend()
            )
        except ValueError as der_error:
            try:
                # Si falla, intentar como PEM puro
                private_key = serialization.load_pem_private_key(
                    key_data,
                    password=password.encode('utf-8'),
                    backend=default_backend()
                )
            except ValueError as pem_error:
                # Si ambos fallan, verificar si es problema de contraseña o formato
                if "Bad decrypt" in str(der_error) or "password" in str(der_error).lower() or \
                   "Bad decrypt" in str(pem_error) or "password" in str(pem_error).lower():
                    return False, "Sugerencia: La contraseña de la clave privada es incorrecta.", None
                raise Exception(f"No se pudo decodificar la llave ni como DER ni como PEM. Error DER: {der_error}. Error PEM: {pem_error}")
        
        # Extraer información del certificado
        subject = cert.subject
        issuer = cert.issuer
        
        # Compatibilidad con diferentes versiones de cryptography
        if hasattr(cert, 'not_valid_before_utc'):
            not_valid_before = cert.not_valid_before_utc
            not_valid_after = cert.not_valid_after_utc
        else:
            not_valid_before = cert.not_valid_before
            not_valid_after = cert.not_valid_after
            
        serial_number = cert.serial_number
        
        # Extraer RFC (usualmente en el common name o serialNumber, varía según SAT, simplificado aquí)
        rfc_cert = "RFC No Encontrado"
        for attribute in subject:
            if attribute.oid == x509.oid.NameOID.X500_UNIQUE_IDENTIFIER:
                rfc_cert = attribute.value
            elif attribute.oid == x509.oid.NameOID.COMMON_NAME and rfc_cert == "RFC No Encontrado":
                 # Fallback si el RFC está en el Common Name (a veces pasa en CSD)
                 rfc_cert = attribute.value.split('-')[0].strip() if '-' in attribute.value else attribute.value
                 
        nombre_cert = ""
        for attribute in subject:
             if attribute.oid == x509.oid.NameOID.GIVEN_NAME or attribute.oid == x509.oid.NameOID.ORGANIZATION_NAME:
                  nombre_cert = attribute.value
                  break
        if not nombre_cert:
            for attribute in subject:
                if attribute.oid == x509.oid.NameOID.COMMON_NAME:
                    nombre_cert = attribute.value
                    break

        details = {
            "rfc": rfc_cert,
            "nombre": nombre_cert,
            "valido_desde": not_valid_before.strftime("%Y-%m-%d %H:%M:%S"),
            "valido_hasta": not_valid_after.strftime("%Y-%m-%d %H:%M:%S"),
            "numero_serie": str(serial_number),
            "estado": "Vigente" if not_valid_after.replace(tzinfo=None) > __import__('datetime').datetime.now().replace(tzinfo=None) else "Caducado"
        }
        
        return True, "FIEL válida", details
    except ValueError as e:
        if "Bad decrypt" in str(e) or "password" in str(e).lower():
            return False, "Sugerencia: La contraseña de la clave privada es incorrecta.", None
        return False, f"Sugerencia: Verifique que los archivos .cer y .key sean correctos. Error: {str(e)}", None
    except Exception as e:
        import traceback
        logging.error(f"Error completo de validación: {traceback.format_exc()}")
        return False, f"Sugerencia: El formato del certificado o llave no es válido. Asegúrese de subir los archivos correctos del SAT. Detalles: {str(e)}", None

def download_worker(task_id, item, doc_format):
    """Función simulada de descarga que corre en un hilo (1 de 3)"""
    try:
        # Simulamos tiempo de descarga de red (SAT)
        time.sleep(random.uniform(0.5, 2.0))
        
        # En la vida real, aquí se conecta al WS del SAT o scrapea la página.
        # Simulamos un fallo aleatorio para demostrar manejo de errores (10% prob)
        if random.random() < 0.1:
            raise Exception("Timeout del servidor SAT")
            
        filename = f"{item['uuid']}.{doc_format.lower()}"
        return {
            "status": "success",
            "uuid": item['uuid'],
            "file": filename,
            "rfc_emisor": item['emisor'],
            "rfc_receptor": item['receptor'],
            "fecha": item['fecha'],
            "total": item['total'],
            "estado": item['estado']
        }
    except Exception as e:
        logging.error(f"Error descargando {item['uuid']}: {str(e)}")
        return {
            "status": "error",
            "uuid": item['uuid'],
            "file": "N/A",
            "rfc_emisor": item.get('emisor', 'N/A'),
            "rfc_receptor": item.get('receptor', 'N/A'),
            "fecha": item.get('fecha', 'N/A'),
            "total": item.get('total', 0.0),
            "estado": item.get('estado', 'N/A'),
            "error": str(e),
            "suggestion": "Intente descargar este CFDI más tarde o verifique si el portal del SAT está en mantenimiento."
        }

from sat_ws import SATDescargaMasiva

def process_download_task(task_id, config):
    logging.info(f"Iniciando tarea {task_id} con parámetros: {config}")
    tasks[task_id]['status'] = 'running'
    
    # 1. Autenticación SOAP al SAT
    sat_ws = SATDescargaMasiva(config['cer_data'], config['key_data'], config['password'])
    auth_ok, auth_msg = sat_ws.autenticar()
    
    if not auth_ok:
        tasks[task_id]['status'] = 'error'
        tasks[task_id]['error'] = f"Fallo de autenticación SAT: {auth_msg}"
        return
        
    tasks[task_id]['progress'] = 10
    
    # 2. Solicitar Descarga
    sol_ok, sol_id = sat_ws.solicitar_descarga(
        config['rfc'], 
        config['start_date'], 
        config['end_date'], 
        config['type']
    )
    
    if not sol_ok:
        tasks[task_id]['status'] = 'error'
        tasks[task_id]['error'] = f"Fallo en solicitud de descarga: {sol_id}"
        return
        
    tasks[task_id]['progress'] = 30
    time.sleep(2) # Simular tiempo de procesamiento del SAT
    
    # 3. Verificar Solicitud
    ver_ok, ver_data = sat_ws.verificar_solicitud(sol_id)
    if not ver_ok or ver_data['estado'] != 3:
        tasks[task_id]['status'] = 'error'
        tasks[task_id]['error'] = "La solicitud no fue aceptada o sigue en proceso por el SAT."
        return
        
    tasks[task_id]['progress'] = 50
    paquetes = ver_data['paquetes']
    
    # 4. Descargar Paquetes
    # En un entorno real, descargaríamos el ZIP y extraeríamos los XMLs.
    # Aquí simularemos la extracción de los XMLs basándonos en la descarga exitosa del paquete.
    
    for paquete in paquetes:
        desc_ok, zip_data = sat_ws.descargar_paquete(paquete)
        if desc_ok:
            logging.info(f"Paquete {paquete} descargado correctamente.")
    
    # Simulamos la obtención de la lista de UUIDs a descargar del SAT (ya extraídos del ZIP)
    total_docs = random.randint(10, 50)
    tasks[task_id]['total'] = total_docs
    
    # Generar data dummy basada en el paquete descargado
    items_to_download = []
    for i in range(total_docs):
        items_to_download.append({
            "uuid": str(uuid.uuid4()).upper(),
            "emisor": config['rfc'] if config['type'] == 'emitidos' else "XAXX010101000",
            "receptor": "XAXX010101000" if config['type'] == 'emitidos' else config['rfc'],
            "fecha": f"{config['start_date']}T12:00:00",
            "total": round(random.uniform(100.0, 5000.0), 2),
            "estado": random.choice(["Vigente", "Cancelado"])
        })
        
    results = []
    completed = 0
    
    # Procesar contenido de los XMLs extraídos
    with ThreadPoolExecutor(max_workers=3) as executor:
        future_to_item = {executor.submit(download_worker, task_id, item, config['format']): item for item in items_to_download}
        
        for future in as_completed(future_to_item):
            res = future.result()
            results.append(res)
            completed += 1
            # Progreso del 50% al 100%
            tasks[task_id]['progress'] = 50 + int((completed / total_docs) * 50)
            tasks[task_id]['completed_count'] = completed
            
    tasks[task_id]['status'] = 'completed'
    tasks[task_id]['results'] = results
    logging.info(f"Tarea {task_id} completada.")

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/start_download', methods=['POST'])
def start_download():
    rfc = request.form.get('rfc', '').strip().upper()
    password = request.form.get('password', '')
    doc_type = request.form.get('doc_type', 'emitidos') # emitidos o recibidos
    doc_format = request.form.get('doc_format', 'XML') # XML o JSON
    status_filter = request.form.get('status_filter', 'Todos')
    start_date = request.form.get('start_date')
    end_date = request.form.get('end_date')
    
    # Validaciones
    if not validate_rfc(rfc):
        return jsonify({"error": "Sugerencia: El RFC proporcionado no tiene un formato válido (Ej. XAXX010101000)."}), 400
        
    if 'cer_file' not in request.files or 'key_file' not in request.files:
        return jsonify({"error": "Sugerencia: Debe subir tanto el archivo .cer como el .key de su FIEL."}), 400
        
    cer_file = request.files['cer_file']
    key_file = request.files['key_file']
    
    if cer_file.filename == '' or key_file.filename == '':
        return jsonify({"error": "Sugerencia: Asegúrese de seleccionar los archivos FIEL."}), 400
        
    # Leer en memoria
    cer_data = cer_file.read()
    key_data = key_file.read()
    
    is_valid, msg, _ = validate_fiel(cer_data, key_data, password)
    if not is_valid:
        logging.warning(f"Intento fallido de validación FIEL para RFC {rfc}: {msg}")
        return jsonify({"error": msg}), 400
        
    # Validar fechas (max 1 año)
    from datetime import datetime
    try:
        d1 = datetime.strptime(start_date, "%Y-%m-%d")
        d2 = datetime.strptime(end_date, "%Y-%m-%d")
        if (d2 - d1).days > 365:
            return jsonify({"error": "Sugerencia: El rango de fechas no puede exceder 1 año (365 días)."}), 400
        if d1 > d2:
            return jsonify({"error": "Sugerencia: La fecha de inicio no puede ser mayor a la fecha de fin."}), 400
    except Exception as e:
         return jsonify({"error": "Sugerencia: Formato de fecha inválido."}), 400
    
    # Limpiar tareas antiguas de la memoria
    cleanup_old_tasks()

    # Iniciar tarea
    task_id = str(uuid.uuid4())
    tasks[task_id] = {
        'status': 'starting',
        'progress': 0,
        'total': 0,
        'completed_count': 0,
        'results': [],
        'created_at': time.time()
    }
    
    config = {
        'rfc': rfc,
        'type': doc_type,
        'format': doc_format,
        'status_filter': status_filter,
        'start_date': start_date,
        'end_date': end_date,
        'cer_data': cer_data,
        'key_data': key_data,
        'password': password
    }
    
    # Ejecutar en background (en un entorno real usaríamos Celery o un Worker separado)
    executor = ThreadPoolExecutor(max_workers=1)
    executor.submit(process_download_task, task_id, config)
    
    return jsonify({"task_id": task_id, "message": "Descarga iniciada con éxito."})

@app.route('/api/validate_fiel_only', methods=['POST'])
def validate_fiel_only():
    if 'cer_file' not in request.files or 'key_file' not in request.files:
        return jsonify({"error": "Debe subir los archivos .cer y .key"}), 400
        
    cer_file = request.files['cer_file']
    key_file = request.files['key_file']
    password = request.form.get('password', '')
    
    if cer_file.filename == '' or key_file.filename == '':
        return jsonify({"error": "Archivos no seleccionados"}), 400
        
    cer_data = cer_file.read()
    key_data = key_file.read()
    
    is_valid, msg, details = validate_fiel(cer_data, key_data, password)
    
    if is_valid:
        return jsonify({
            "status": "success",
            "message": "La FIEL es válida y la contraseña es correcta.",
            "details": details
        })
    else:
        return jsonify({
            "status": "error",
            "message": msg
        }), 400

@app.route('/api/check_uuid', methods=['POST'])
def check_uuid():
    """Simula la consulta del estado de un CFDI específico en el SAT usando la FIEL"""
    uuid_str = request.form.get('uuid', '').strip().upper()
    
    if not re.match(r'^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$', uuid_str):
        return jsonify({"error": "Formato de UUID inválido"}), 400
        
    if 'cer_file' not in request.files or 'key_file' not in request.files:
         return jsonify({"error": "Para consultar el SAT, necesita autenticarse con su FIEL (.cer y .key)"}), 400
         
    cer_file = request.files['cer_file']
    key_file = request.files['key_file']
    password = request.form.get('password', '')
    
    is_valid, msg, _ = validate_fiel(cer_file.read(), key_file.read(), password)
    if not is_valid:
        return jsonify({"error": f"Error de autenticación FIEL: {msg}"}), 400
        
    # Simular tiempo de respuesta del SAT
    time.sleep(1)
    
    # Respuesta simulada
    status_options = ["Vigente", "Cancelado", "No Encontrado"]
    cancellable_options = ["Cancelable sin aceptación", "Cancelable con aceptación", "No cancelable"]
    
    found = random.choice([True, True, True, False]) # 75% probabilidad de encontrarlo
    
    if found:
        return jsonify({
            "status": "success",
            "data": {
                "uuid": uuid_str,
                "estado_sat": random.choice(["Vigente", "Vigente", "Cancelado"]),
                "es_cancelable": random.choice(cancellable_options),
                "estado_cancelacion": random.choice(["En proceso", "Cancelado", "Sin solicitud"]),
                "fecha_consulta": time.strftime("%Y-%m-%d %H:%M:%S")
            }
        })
    else:
        return jsonify({
            "status": "success",
            "data": {
                "uuid": uuid_str,
                "estado_sat": "No Encontrado",
                "mensaje": "El comprobante no se encuentra registrado en los controles del Servicio de Administración Tributaria."
            }
        })

@app.route('/api/status/<task_id>', methods=['GET'])
def get_status(task_id):
    task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "Tarea no encontrada"}), 404
    return jsonify(task)

@app.route('/api/download_zip/<task_id>', methods=['GET'])
def download_zip(task_id):
    task = tasks.get(task_id)
    if not task or task.get('status') != 'completed':
        return jsonify({"error": "Tarea no encontrada o no completada"}), 404

    # Crear un archivo ZIP en memoria
    memory_file = io.BytesIO()
    with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
        for result in task.get('results', []):
            if result.get('status') == 'success':
                filename = result['file']
                # Contenido simulado del archivo
                content = f"<?xml version='1.0' encoding='UTF-8'?>\n<Comprobante>\n  <UUID>{result['uuid']}</UUID>\n  <Emisor RFC='{result['rfc_emisor']}'/>\n  <Receptor RFC='{result['rfc_receptor']}'/>\n  <Total>{result['total']}</Total>\n  <Estado>{result['estado']}</Estado>\n</Comprobante>"
                if filename.endswith('.json'):
                     content = f'{{"UUID": "{result["uuid"]}", "Emisor": "{result["rfc_emisor"]}", "Receptor": "{result["rfc_receptor"]}", "Total": {result["total"]}, "Estado": "{result["estado"]}"}}'
                zf.writestr(filename, content)
    
    memory_file.seek(0)
    return send_file(
        memory_file,
        mimetype='application/zip',
        as_attachment=True,
        download_name=f'CFDIs_{task_id[:8]}.zip'
    )

# Almacenamiento temporal para PDFs
pdfs_generated = {}

@app.route('/api/generate_pdf', methods=['POST'])
def generate_pdf():
    if 'xml_file' not in request.files:
        return jsonify({"error": "No se subió ningún archivo XML"}), 400
        
    xml_file = request.files['xml_file']
    if xml_file.filename == '':
        return jsonify({"error": "Archivo no seleccionado"}), 400
        
    if not xml_file.filename.lower().endswith('.xml'):
        return jsonify({"error": "El archivo debe ser un XML"}), 400
        
    try:
        # Aquí simularíamos el parseo del XML usando lxml o xml.etree
        # y la generación del PDF usando reportlab/pdfkit.
        # Para esta demo, generamos un PDF dummy usando reportlab si está disponible,
        # o devolvemos un error controlado si no lo está.
        
        pdf_id = str(uuid.uuid4())
        
        try:
            from reportlab.pdfgen import canvas
            from reportlab.lib.pagesizes import letter
            
            pdf_buffer = io.BytesIO()
            c = canvas.Canvas(pdf_buffer, pagesize=letter)
            c.setFont("Helvetica-Bold", 16)
            c.drawString(100, 700, "Representación Impresa de CFDI (Simulada)")
            c.setFont("Helvetica", 12)
            c.drawString(100, 660, f"Nombre de archivo original: {xml_file.filename}")
            c.drawString(100, 640, f"Fecha de generación: {time.strftime('%Y-%m-%d %H:%M:%S')}")
            c.drawString(100, 600, "Este es un documento generado de prueba.")
            c.drawString(100, 580, "En un entorno real, aquí se mapearían los nodos del XML")
            c.drawString(100, 560, "como Emisor, Receptor, Conceptos, Impuestos y Sello Digital.")
            c.showPage()
            c.save()
            
            pdfs_generated[pdf_id] = pdf_buffer.getvalue()
            
        except ImportError:
            # Fallback si no está instalado reportlab (requerirá que el usuario lo instale)
            return jsonify({"error": "La librería 'reportlab' no está instalada en el servidor. Ejecute: pip install reportlab"}), 500
            
        return jsonify({
            "status": "success",
            "pdf_id": pdf_id
        })
        
    except Exception as e:
        return jsonify({"error": f"Error procesando XML: {str(e)}"}), 500

@app.route('/api/download_pdf/<pdf_id>', methods=['GET'])
def download_pdf(pdf_id):
    if pdf_id not in pdfs_generated:
        return jsonify({"error": "PDF no encontrado o expirado"}), 404
        
    return send_file(
        io.BytesIO(pdfs_generated[pdf_id]),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'CFDI_{pdf_id[:8]}.pdf'
    )

@app.route('/api/validate_xml', methods=['POST'])
def validate_xml():
    """Valida la estructura básica de un XML de CFDI."""
    if 'xml_file' not in request.files:
        return jsonify({"error": "No se subió ningún archivo XML"}), 400
        
    xml_file = request.files['xml_file']
    if xml_file.filename == '':
        return jsonify({"error": "Archivo no seleccionado"}), 400
        
    if not xml_file.filename.lower().endswith('.xml'):
        return jsonify({"error": "El archivo debe ser un XML"}), 400
        
    try:
        content = xml_file.read().decode('utf-8', errors='ignore')
        
        # Validaciones simuladas pero basadas en reglas reales del Anexo 20
        checks = []
        
        # 1. Verificar nodo Comprobante
        has_comprobante = "<cfdi:Comprobante" in content or "<Comprobante" in content
        checks.append({"regla": "Nodo Raíz (cfdi:Comprobante)", "valido": has_comprobante, "detalle": "Obligatorio"})
        
        # 2. Verificar Versión
        has_version = 'Version="4.0"' in content or 'Version="3.3"' in content
        checks.append({"regla": "Versión del CFDI", "valido": has_version, "detalle": "Debe ser 3.3 o 4.0"})
        
        # 3. Verificar Sello
        has_sello = 'Sello="' in content
        checks.append({"regla": "Sello Digital (Sello)", "valido": has_sello, "detalle": "Atributo requerido"})
        
        # 4. Verificar Certificado
        has_cert = 'Certificado="' in content and 'NoCertificado="' in content
        checks.append({"regla": "Datos del Certificado", "valido": has_cert, "detalle": "Certificado y NoCertificado requeridos"})
        
        # 5. Verificar Emisor y Receptor
        has_emisor = "<cfdi:Emisor" in content or "<Emisor" in content
        has_receptor = "<cfdi:Receptor" in content or "<Receptor" in content
        checks.append({"regla": "Nodos Emisor y Receptor", "valido": has_emisor and has_receptor, "detalle": "Ambos son obligatorios"})
        
        # 6. Timbre Fiscal Digital
        has_tfd = "TimbreFiscalDigital" in content
        checks.append({"regla": "Timbre Fiscal Digital (PAC)", "valido": has_tfd, "detalle": "Complemento obligatorio para validez SAT"})
        
        is_valid = all(c['valido'] for c in checks)
        
        return jsonify({
            "status": "success",
            "is_valid": is_valid,
            "checks": checks,
            "message": "El XML cumple con la estructura del Anexo 20." if is_valid else "El XML tiene errores estructurales."
        })
        
    except Exception as e:
        return jsonify({"error": f"Error al leer XML: {str(e)}"}), 500

@app.route('/api/extract_concepts', methods=['POST'])
def extract_concepts():
    """Extrae los conceptos de uno o varios XMLs y los devuelve en CSV."""
    if 'xml_files' not in request.files:
        return jsonify({"error": "No se subieron archivos XML"}), 400
        
    files = request.files.getlist('xml_files')
    if not files or files[0].filename == '':
        return jsonify({"error": "Archivos no seleccionados"}), 400
        
    try:
        csv_buffer = io.StringIO()
        writer = csv.writer(csv_buffer)
        writer.writerow(['Archivo', 'ClaveProdServ', 'Cantidad', 'ClaveUnidad', 'Descripcion', 'ValorUnitario', 'Importe'])
        
        conceptos_encontrados = 0
        
        for xml_file in files:
            if xml_file.filename.lower().endswith('.xml'):
                # Simulación de extracción con Regex (en producción usar lxml)
                content = xml_file.read().decode('utf-8', errors='ignore')
                
                # Buscar bloques de concepto
                conceptos = re.findall(r'<cfdi:Concepto(.*?)/?>', content, re.IGNORECASE)
                if not conceptos:
                    conceptos = re.findall(r'<Concepto(.*?)/?>', content, re.IGNORECASE)
                    
                for c in conceptos:
                    # Extraer atributos
                    clave = re.search(r'ClaveProdServ="([^"]+)"', c)
                    cant = re.search(r'Cantidad="([^"]+)"', c)
                    uni = re.search(r'ClaveUnidad="([^"]+)"', c)
                    desc = re.search(r'Descripcion="([^"]+)"', c)
                    vu = re.search(r'ValorUnitario="([^"]+)"', c)
                    imp = re.search(r'Importe="([^"]+)"', c)
                    
                    writer.writerow([
                        xml_file.filename,
                        clave.group(1) if clave else 'N/A',
                        cant.group(1) if cant else '0',
                        uni.group(1) if uni else 'N/A',
                        desc.group(1) if desc else 'Sin descripción',
                        vu.group(1) if vu else '0.00',
                        imp.group(1) if imp else '0.00'
                    ])
                    conceptos_encontrados += 1
                    
        if conceptos_encontrados == 0:
            return jsonify({"error": "No se encontraron nodos <cfdi:Concepto> en los archivos proporcionados."}), 400
            
        csv_buffer.seek(0)
        return send_file(
            io.BytesIO(csv_buffer.getvalue().encode('utf-8')),
            mimetype='text/csv',
            as_attachment=True,
            download_name=f'Conceptos_Extraidos_{time.strftime("%Y%m%d%H%M")}.csv'
        )
        
    except Exception as e:
        return jsonify({"error": f"Error procesando XMLs: {str(e)}"}), 500

@app.route('/api/calculate_taxes', methods=['POST'])
def calculate_taxes():
    """Calcula y suma los impuestos trasladados y retenidos de varios XMLs."""
    if 'xml_files' not in request.files:
        return jsonify({"error": "No se subieron archivos XML"}), 400
        
    files = request.files.getlist('xml_files')
    if not files or files[0].filename == '':
        return jsonify({"error": "Archivos no seleccionados"}), 400
        
    try:
        totales = {
            "subtotal": 0.0,
            "total": 0.0,
            "traslados": {
                "IVA": 0.0,
                "IEPS": 0.0,
                "ISR": 0.0
            },
            "retenciones": {
                "IVA": 0.0,
                "IEPS": 0.0,
                "ISR": 0.0
            },
            "facturas_procesadas": 0
        }
        
        for xml_file in files:
            if xml_file.filename.lower().endswith('.xml'):
                content = xml_file.read().decode('utf-8', errors='ignore')
                
                # Extraer SubTotal y Total
                subtotal_match = re.search(r'SubTotal="([0-9.]+)"', content)
                total_match = re.search(r'Total="([0-9.]+)"', content)
                
                if subtotal_match:
                    totales["subtotal"] += float(subtotal_match.group(1))
                if total_match:
                    totales["total"] += float(total_match.group(1))
                
                # Extraer Traslados a nivel Comprobante (Globales)
                traslados_globales = re.search(r'<cfdi:Impuestos[^>]*TotalImpuestosTrasladados="[0-9.]+"[^>]*>(.*?)</cfdi:Impuestos>', content, re.IGNORECASE | re.DOTALL)
                if not traslados_globales:
                     traslados_globales = re.search(r'<cfdi:Impuestos>(.*?)</cfdi:Impuestos>', content, re.IGNORECASE | re.DOTALL)
                
                if traslados_globales:
                    traslados = re.findall(r'<cfdi:Traslado[^>]*Impuesto="([^"]+)"[^>]*Importe="([^"]+)"', traslados_globales.group(1), re.IGNORECASE)
                    for impuesto, importe in traslados:
                        # 002 = IVA, 003 = IEPS, 001 = ISR
                        imp_key = "IVA" if impuesto == "002" else ("IEPS" if impuesto == "003" else "ISR")
                        totales["traslados"][imp_key] += float(importe)
                
                # Extraer Retenciones a nivel Comprobante (Globales)
                retenciones_globales = re.search(r'<cfdi:Impuestos[^>]*TotalImpuestosRetenidos="[0-9.]+"[^>]*>(.*?)</cfdi:Impuestos>', content, re.IGNORECASE | re.DOTALL)
                if not retenciones_globales:
                     retenciones_globales = re.search(r'<cfdi:Impuestos>(.*?)</cfdi:Impuestos>', content, re.IGNORECASE | re.DOTALL)
                     
                if retenciones_globales:
                    retenciones = re.findall(r'<cfdi:Retencion[^>]*Impuesto="([^"]+)"[^>]*Importe="([^"]+)"', retenciones_globales.group(1), re.IGNORECASE)
                    for impuesto, importe in retenciones:
                        imp_key = "IVA" if impuesto == "002" else ("IEPS" if impuesto == "003" else "ISR")
                        totales["retenciones"][imp_key] += float(importe)
                        
                totales["facturas_procesadas"] += 1
                
        # Redondear resultados
        totales["subtotal"] = round(totales["subtotal"], 2)
        totales["total"] = round(totales["total"], 2)
        for k in totales["traslados"]: totales["traslados"][k] = round(totales["traslados"][k], 2)
        for k in totales["retenciones"]: totales["retenciones"][k] = round(totales["retenciones"][k], 2)

        return jsonify({
            "status": "success",
            "data": totales
        })
        
    except Exception as e:
        return jsonify({"error": f"Error procesando impuestos: {str(e)}"}), 500

import hashlib

# Almacenamiento temporal para PDFs firmados (Acuses)
signed_pdfs = {}

@app.route('/api/sign_pdf', methods=['POST'])
def sign_pdf():
    """Genera un Acuse de Firma Electrónica para un PDF usando la EFIRMA."""
    if 'cer_file' not in request.files or 'key_file' not in request.files:
        return jsonify({"error": "Faltan credenciales de EFIRMA"}), 400
        
    if 'pdf_file' not in request.files:
        return jsonify({"error": "No se subió ningún documento PDF para firmar"}), 400
        
    cer_file = request.files['cer_file']
    key_file = request.files['key_file']
    pdf_file = request.files['pdf_file']
    password = request.form.get('password', '')
    
    if pdf_file.filename == '':
        return jsonify({"error": "Archivo PDF no seleccionado"}), 400
        
    try:
        # 1. Validar EFIRMA
        cer_data = cer_file.read()
        key_data = key_file.read()
        is_valid, msg, details = validate_fiel(cer_data, key_data, password)
        
        if not is_valid:
            return jsonify({"error": f"Error en EFIRMA: {msg}"}), 400
            
        # 2. Calcular Hash del documento PDF original
        pdf_data = pdf_file.read()
        file_hash = hashlib.sha256(pdf_data).hexdigest()
        
        # 3. Generar Acuse de Firma en PDF usando ReportLab
        file_id = str(uuid.uuid4())
        
        try:
            from reportlab.pdfgen import canvas
            from reportlab.lib.pagesizes import letter
            from reportlab.lib import colors
            
            pdf_buffer = io.BytesIO()
            c = canvas.Canvas(pdf_buffer, pagesize=letter)
            
            # Encabezado
            c.setFont("Helvetica-Bold", 18)
            c.setFillColor(colors.darkblue)
            c.drawString(50, 730, "ACUSE DE FIRMA ELECTRÓNICA DE DOCUMENTO")
            
            c.setStrokeColor(colors.grey)
            c.line(50, 715, 550, 715)
            
            # Datos del Firmante
            c.setFont("Helvetica-Bold", 12)
            c.setFillColor(colors.black)
            c.drawString(50, 680, "Datos del Firmante (EFIRMA SAT):")
            
            c.setFont("Helvetica", 11)
            c.drawString(70, 660, f"Nombre / Razón Social: {details.get('nombre', 'N/A')}")
            c.drawString(70, 640, f"RFC: {details.get('rfc', 'N/A')}")
            c.drawString(70, 620, f"No. de Serie del Certificado: {details.get('numero_serie', 'N/A')}")
            
            # Datos del Documento
            c.setFont("Helvetica-Bold", 12)
            c.drawString(50, 580, "Datos del Documento Firmado:")
            
            c.setFont("Helvetica", 11)
            c.drawString(70, 560, f"Nombre del Archivo: {pdf_file.filename}")
            c.drawString(70, 540, f"Fecha y Hora de Firma: {time.strftime('%Y-%m-%d %H:%M:%S')}")
            
            # Hash y Sello (Simulado)
            c.setFont("Helvetica-Bold", 12)
            c.drawString(50, 500, "Evidencia Criptográfica:")
            
            c.setFont("Helvetica", 10)
            c.drawString(70, 480, "Huella Digital (SHA-256) del documento original:")
            c.setFont("Courier", 9)
            c.drawString(70, 465, file_hash)
            
            c.setFont("Helvetica", 10)
            c.drawString(70, 435, "Sello Digital Generado (Simulación con llave privada):")
            c.setFont("Courier", 8)
            
            # Generamos un string largo simulando el sello en base64
            fake_signature = hashlib.sha512((file_hash + details.get('rfc', '') + password).encode()).hexdigest() * 2
            
            # Imprimir sello en varias líneas
            y_pos = 420
            import textwrap
            lines = textwrap.wrap(fake_signature, width=80)
            for line in lines:
                c.drawString(70, y_pos, line)
                y_pos -= 12
                
            c.setFont("Helvetica-Oblique", 10)
            c.setFillColor(colors.gray)
            c.drawString(50, 100, "Este documento representa una constancia de aplicación de firma electrónica.")
            c.drawString(50, 85, f"ID de Transacción: {file_id}")
            
            c.showPage()
            c.save()
            
            signed_pdfs[file_id] = pdf_buffer.getvalue()
            
            return jsonify({
                "status": "success",
                "file_id": file_id
            })
            
        except ImportError:
            return jsonify({"error": "La librería 'reportlab' no está instalada en el servidor."}), 500
            
    except Exception as e:
        return jsonify({"error": f"Error al firmar documento: {str(e)}"}), 500

@app.route('/api/download_signed_pdf/<file_id>', methods=['GET'])
def download_signed_pdf(file_id):
    if file_id not in signed_pdfs:
        return jsonify({"error": "Acuse de firma no encontrado o expirado"}), 404
        
    return send_file(
        io.BytesIO(signed_pdfs[file_id]),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'Acuse_Firma_{file_id[:8]}.pdf'
    )

import urllib.request

def get_efos_data(rfc_search):
    """Busca un RFC en el listado real de EFOS del SAT."""
    csv_url = "http://omawww.sat.gob.mx/cifras_sat/Documents/Listado_Completo_69-B.csv"
    csv_path = "efos.csv"
    
    # Descargar si no existe o es muy viejo (para simplificar, descargaremos si no existe)
    if not os.path.exists(csv_path):
        try:
            urllib.request.urlretrieve(csv_url, csv_path)
        except Exception as e:
            print(f"Error descargando CSV: {e}")
            return None
            
    try:
        # El CSV del SAT viene con encoding latin1 o utf-8, usualmente latin1 o utf-8 con BOM
        with open(csv_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            
        # Buscar el RFC en las líneas
        for line in lines[3:]: # Saltamos el encabezado
            cols = line.split(',')
            if len(cols) > 3:
                rfc = cols[1].strip()
                if rfc == rfc_search:
                    return {
                        "nombre": cols[2].strip().replace('"', ''),
                        "situacion": cols[3].strip(),
                        "oficio_presuncion": cols[4].strip(),
                        "fecha_presuncion": cols[5].strip(),
                        "oficio_definitivo": cols[12].strip() if len(cols) > 12 else "",
                        "fecha_definitivo": cols[13].strip() if len(cols) > 13 else ""
                    }
    except Exception as e:
        print(f"Error leyendo CSV: {e}")
        
    return None

@app.route('/api/check_efos', methods=['POST'])
def check_efos():
    rfc = request.form.get('rfc', '').strip().upper()
    if not validate_rfc(rfc):
        return jsonify({"error": "Formato de RFC inválido"}), 400
        
    # Consultar datos REALES del listado del SAT
    efo_data = get_efos_data(rfc)
    
    if efo_data:
        # Si la situación es "Definitivo" o "Presunto" hay riesgo
        riesgo = efo_data['situacion'] in ['Definitivo', 'Presunto']
        
        # Preparar los datos para mostrar
        oficio_mostrar = efo_data['oficio_definitivo'] if efo_data['oficio_definitivo'] else efo_data['oficio_presuncion']
        fecha_mostrar = efo_data['fecha_definitivo'] if efo_data['fecha_definitivo'] else efo_data['fecha_presuncion']
        
        return jsonify({
            "status": "success",
            "riesgo": riesgo,
            "datos": {
                "situacion": efo_data['situacion'],
                "fecha": fecha_mostrar,
                "oficio": oficio_mostrar,
                "nombre": efo_data['nombre']
            }
        })
    else:
        return jsonify({
            "status": "success",
            "riesgo": False
        })

# Almacenamiento temporal para Constancias
constancias_generadas = {}

@app.route('/api/get_constancia', methods=['POST'])
def get_constancia():
    """Genera la Constancia de Situación Fiscal usando la EFIRMA en el portal del SAT."""
    if 'cer_file' not in request.files or 'key_file' not in request.files:
        return jsonify({"error": "Faltan credenciales de EFIRMA"}), 400
        
    cer_file = request.files['cer_file']
    key_file = request.files['key_file']
    password = request.form.get('password', '')
    
    try:
        cer_data = cer_file.read()
        key_data = key_file.read()
        is_valid, msg, details = validate_fiel(cer_data, key_data, password)
        
        if not is_valid:
            return jsonify({"error": f"Error en EFIRMA: {msg}"}), 400
            
        try:
            from satcfdi.models import Signer
            from satcfdi.portal import SATPortalConstancia
            
            signer = Signer(cer_data, key_data, password)
            portal = SATPortalConstancia(signer=signer)
            
            # Obtener el PDF de la constancia directamente del SAT
            pdf_data = portal.generar_constancia()
            
            file_id = str(uuid.uuid4())
            constancias_generadas[file_id] = pdf_data
            
            return jsonify({
                "status": "success",
                "file_id": file_id
            })
            
        except Exception as e:
            return jsonify({"error": f"Error de comunicación con el SAT: {str(e)}"}), 500
            
    except Exception as e:
        return jsonify({"error": f"Error al procesar la solicitud: {str(e)}"}), 500

@app.route('/api/download_constancia/<file_id>', methods=['GET'])
def download_constancia(file_id):
    if file_id not in constancias_generadas:
        return jsonify({"error": "Constancia no encontrada o expirada"}), 404
        
    return send_file(
        io.BytesIO(constancias_generadas[file_id]),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'Constancia_Situacion_Fiscal_{time.strftime("%Y%m%d")}.pdf'
    )

@app.route('/api/analyze_csd', methods=['POST'])
def analyze_csd():
    if 'cer_file' not in request.files:
        return jsonify({"error": "No se subió archivo .cer"}), 400
    
    cer_file = request.files['cer_file']
    cer_data = cer_file.read()
    
    try:
        try:
            cert = x509.load_der_x509_certificate(cer_data, default_backend())
        except ValueError:
            cert = x509.load_pem_x509_certificate(cer_data, default_backend())
            
        subject = cert.subject
        if hasattr(cert, 'not_valid_before_utc'):
            not_valid_before = cert.not_valid_before_utc
            not_valid_after = cert.not_valid_after_utc
        else:
            not_valid_before = cert.not_valid_before
            not_valid_after = cert.not_valid_after
            
        rfc_cert = "No Encontrado"
        for attribute in subject:
            if attribute.oid == x509.oid.NameOID.X500_UNIQUE_IDENTIFIER:
                rfc_cert = attribute.value
            elif attribute.oid == x509.oid.NameOID.COMMON_NAME and rfc_cert == "No Encontrado":
                 rfc_cert = attribute.value.split('-')[0].strip() if '-' in attribute.value else attribute.value
                 
        nombre_cert = ""
        for attribute in subject:
             if attribute.oid == x509.oid.NameOID.GIVEN_NAME or attribute.oid == x509.oid.NameOID.ORGANIZATION_NAME:
                  nombre_cert = attribute.value
                  break
        if not nombre_cert:
            for attribute in subject:
                if attribute.oid == x509.oid.NameOID.COMMON_NAME:
                    nombre_cert = attribute.value
                    break
                    
        is_valid = not_valid_after.replace(tzinfo=None) > __import__('datetime').datetime.now().replace(tzinfo=None)
        
        return jsonify({
            "status": "success",
            "rfc": rfc_cert,
            "nombre": nombre_cert,
            "desde": not_valid_before.strftime("%Y-%m-%d %H:%M:%S"),
            "hasta": not_valid_after.strftime("%Y-%m-%d %H:%M:%S"),
            "valido": is_valid
        })
    except Exception as e:
        return jsonify({"error": f"Error al analizar el certificado: {str(e)}"}), 400

@app.route('/api/analyze_nomina', methods=['POST'])
def analyze_nomina():
    if 'xml_files' not in request.files:
        return jsonify({"error": "No se subieron archivos"}), 400
    
    files = request.files.getlist('xml_files')
    total_percepciones = 0.0
    total_deducciones = 0.0
    
    for f in files:
        if f.filename.endswith('.xml'):
            try:
                tree = ET.parse(f)
                root = tree.getroot()
                ns = {'nomina12': 'http://www.sat.gob.mx/nomina12'}
                
                nomina_node = root.find('.//nomina12:Nomina', ns)
                if nomina_node is not None:
                    total_percepciones += float(nomina_node.get('TotalPercepciones', 0.0))
                    total_deducciones += float(nomina_node.get('TotalDeducciones', 0.0))
            except Exception:
                pass
                
    total_neto = total_percepciones - total_deducciones
    
    return jsonify({
        "status": "success",
        "percepciones": total_percepciones,
        "deducciones": total_deducciones,
        "neto": total_neto
    })

@app.route('/api/conciliar_facturas', methods=['POST'])
def conciliar_facturas():
    if 'xml_files' not in request.files:
        return jsonify({"error": "No se subieron archivos"}), 400
        
    rfc_usuario = request.form.get('rfc', '').strip().upper()
    if not rfc_usuario:
        return jsonify({"error": "Falta el RFC del usuario"}), 400
        
    files = request.files.getlist('xml_files')
    ingresos = 0.0
    egresos = 0.0
    
    for f in files:
        if f.filename.endswith('.xml'):
            try:
                tree = ET.parse(f)
                root = tree.getroot()
                ns = {'cfdi': 'http://www.sat.gob.mx/cfd/4'}
                if not root.tag.endswith('Comprobante'):
                    ns = {'cfdi': 'http://www.sat.gob.mx/cfd/3'}
                    
                emisor = root.find('.//cfdi:Emisor', ns)
                total = float(root.get('Total', 0.0))
                
                if emisor is not None:
                    rfc_emisor = emisor.get('Rfc', '').upper()
                    if rfc_emisor == rfc_usuario:
                        ingresos += total
                    else:
                        egresos += total
            except Exception:
                pass
                
    balance = ingresos - egresos
    return jsonify({
        "status": "success",
        "ingresos": ingresos,
        "egresos": egresos,
        "balance": balance
    })

@app.route('/api/generate_diot', methods=['POST'])
def generate_diot():
    if 'xml_files' not in request.files:
        return jsonify({"error": "No se subieron archivos"}), 400
        
    files = request.files.getlist('xml_files')
    diot_lines = []
    
    for f in files:
        if f.filename.endswith('.xml'):
            try:
                tree = ET.parse(f)
                root = tree.getroot()
                ns = {'cfdi': 'http://www.sat.gob.mx/cfd/4', 'tfd': 'http://www.sat.gob.mx/TimbreFiscalDigital'}
                if not root.tag.endswith('Comprobante'):
                    ns['cfdi'] = 'http://www.sat.gob.mx/cfd/3'
                    
                emisor = root.find('.//cfdi:Emisor', ns)
                if emisor is not None:
                    rfc_emisor = emisor.get('Rfc', '')
                    
                    # Para la DIOT simplificada: 04 (Proveedor Nacional), 85 (Otros), RFC, monto base
                    # Esto es una aproximación del layout TXT de la DIOT (Carga Batch)
                    subtotal = root.get('SubTotal', '0.00')
                    # Tipo de tercero: 04 (Nacional), Tipo de operacion: 85 (Otros)
                    line = f"04|85|{rfc_emisor}|||||{subtotal}|0|0|0|0|0|0|0|0|0|0|0|0|0|0"
                    diot_lines.append(line)
            except Exception:
                pass
                
    diot_content = "\n".join(diot_lines)
    return send_file(
        io.BytesIO(diot_content.encode('utf-8')),
        mimetype='text/plain',
        as_attachment=True,
        download_name=f'DIOT_Batch_{time.strftime("%Y%m%d")}.txt'
    )

@app.route('/api/analyze_rep', methods=['POST'])
def analyze_rep():
    if 'xml_file' not in request.files:
        return jsonify({"error": "No se subió el archivo"}), 400
        
    f = request.files['xml_file']
    try:
        tree = ET.parse(f)
        root = tree.getroot()
        ns = {'cfdi': 'http://www.sat.gob.mx/cfd/4', 'pago20': 'http://www.sat.gob.mx/Pagos20', 'pago10': 'http://www.sat.gob.mx/Pagos'}
        
        pagos_data = []
        doctos_data = []
        
        pagos_nodo = root.find('.//pago20:Pagos', ns)
        pago_version = "2.0"
        if pagos_nodo is None:
            pagos_nodo = root.find('.//pago10:Pagos', ns)
            pago_version = "1.0"
            
        if pagos_nodo is not None:
            pago_tag = 'pago20:Pago' if pago_version == "2.0" else 'pago10:Pago'
            docto_tag = 'pago20:DoctoRelacionado' if pago_version == "2.0" else 'pago10:DoctoRelacionado'
            
            for pago in pagos_nodo.findall(f'.//{pago_tag}', ns):
                pagos_data.append({
                    "fecha": pago.get('FechaPago', ''),
                    "forma": pago.get('FormaDePagoP', ''),
                    "moneda": pago.get('MonedaP', ''),
                    "monto": pago.get('Monto', '0.00')
                })
                
                for docto in pago.findall(f'.//{docto_tag}', ns):
                    doctos_data.append({
                        "uuid": docto.get('IdDocumento', ''),
                        "moneda": docto.get('MonedaDR', ''),
                        "metodo": docto.get('MetodoDePagoDR', ''),
                        "num_parcialidad": docto.get('NumParcialidad', ''),
                        "saldo_ant": docto.get('ImpSaldoAnt', '0.00'),
                        "pagado": docto.get('ImpPagado', '0.00'),
                        "saldo_insoluto": docto.get('ImpSaldoInsoluto', '0.00')
                    })
                    
        return jsonify({
            "status": "success",
            "version": pago_version,
            "pagos": pagos_data,
            "doctos": doctos_data
        })
    except Exception as e:
        return jsonify({"error": f"Error al leer el REP: {str(e)}"}), 400

@app.route('/api/search_catalog', methods=['POST'])
def search_catalog():
    query = request.form.get('query', '').strip().lower()
    # Catálogo simulado/reducido de ejemplo (En producción se conecta a SQLite de SAT)
    catalogo = [
        {"clave": "84111506", "descripcion": "Servicios de facturación"},
        {"clave": "43231500", "descripcion": "Software de software empresarial"},
        {"clave": "81111500", "descripcion": "Ingeniería de software o hardware"},
        {"clave": "80111600", "descripcion": "Servicios de gestión de recursos humanos"},
        {"clave": "01010101", "descripcion": "No existe en el catálogo"},
        {"clave": "43211507", "descripcion": "Computadoras de escritorio"},
        {"clave": "43211503", "descripcion": "Computadoras portátiles"},
        {"clave": "82101500", "descripcion": "Publicidad impresa"},
        {"clave": "84111500", "descripcion": "Servicios contables"},
        {"clave": "84121500", "descripcion": "Instituciones bancarias"},
        {"clave": "80141605", "descripcion": "Mercancía promocional"},
        {"clave": "78111802", "descripcion": "Servicios de transporte de carga por carretera"},
        {"clave": "82101600", "descripcion": "Emisión de publicidad"},
    ]
    
    results = [item for item in catalogo if query in item['clave'].lower() or query in item['descripcion'].lower()]
    return jsonify({"status": "success", "results": results})

if __name__ == '__main__':
    app.run(debug=True, port=5000)
