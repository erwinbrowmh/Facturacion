$(document).ready(function() {
    // --- NAVEGACIÓN EN PÁGINA ÚNICA ---
    $('.menu-item').on('click', function(e) {
        e.preventDefault();
        
        // Remover clase activa de todos los items
        $('.menu-item').removeClass('active');
        // Agregar clase activa al clickeado
        $(this).addClass('active');
        
        var targetId = $(this).data('target');
        var targetElement = $('#' + targetId);
        
        // Actualizar URL sin recargar
        window.history.pushState(null, null, '#' + targetId);
        
        // Cerrar sidebar en móviles
        if ($(window).width() <= 768) {
            $('.sidebar').removeClass('open');
        }
        
        // Scroll top (suave) con margen
        if(targetElement.length) {
            $('html, body').animate({
                scrollTop: targetElement.offset().top - 30
            }, 500);
        }
    });

    // Manejar navegación al cargar la página si hay un hash en la URL
    if (window.location.hash) {
        var target = window.location.hash.substring(1);
        var menuItem = $('.menu-item[data-target="' + target + '"]');
        if (menuItem.length) {
            // Dar un pequeño tiempo para que renderice
            setTimeout(function() {
                menuItem.click();
            }, 300);
        }
    }

    // Actualizar clase activa al hacer scroll
    var toolSections = $('.tool-section');
    $(window).on('scroll', function() {
        var scrollPos = $(document).scrollTop();
        toolSections.each(function() {
            var top = $(this).offset().top - 100; // Margen de detección
            var bottom = top + $(this).outerHeight();
            if (scrollPos >= top && scrollPos <= bottom) {
                var currentId = $(this).attr('id');
                $('.menu-item').removeClass('active');
                $('.menu-item[data-target="' + currentId + '"]').addClass('active');
            }
        });
    });

    // Toggle para menú en móviles
    $('#mobileToggle').on('click', function() {
        $('.sidebar').toggleClass('open');
    });

    // --- ESTADO GLOBAL EFIRMA ---
    let globalCerFile = null;
    let globalKeyFile = null;
    let globalPassword = "";
    
    // Función para verificar si hay sesión activa
    function isAuthActive() {
        return globalCerFile !== null && globalKeyFile !== null && globalPassword !== "";
    }

    // Alerta genérica si falta sesión
    function showAuthRequiredAlert() {
        Swal.fire({
            icon: 'warning',
            title: 'Sesión Requerida',
            text: 'Debes cargar y validar tu EFIRMA en la sección "Credenciales EFIRMA" (arriba) antes de usar esta herramienta.',
            confirmButtonText: 'Ir a Credenciales'
        }).then((result) => {
            if (result.isConfirmed) {
                $('html, body').animate({ scrollTop: $('#auth-global').offset().top - 80 }, 500);
            }
        });
    }

    // Formulario de Autenticación Global (Reemplaza a Validar FIEL)
    $('#globalAuthForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnGlobalAuth');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Validando EFIRMA...');
        $('#auth-success-alert').hide();

        $.ajax({
            url: '/api/validate_fiel_only',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                var d = response.details;
                
                if (d.estado === 'Vigente') {
                    // Guardar en estado global
                    globalCerFile = $('#g_cer_file')[0].files[0];
                    globalKeyFile = $('#g_key_file')[0].files[0];
                    globalPassword = $('#g_password').val();
                    
                    $('#auth-success-details').html(`<strong>RFC:</strong> ${d.rfc} <br><strong>Titular:</strong> ${d.nombre}`);
                    $('#globalAuthForm').slideUp();
                    $('#auth-success-alert').slideDown();
                    
                    Swal.fire({
                        icon: 'success',
                        title: 'EFIRMA Cargada',
                        text: 'Tus credenciales han sido validadas y están listas para usarse en las demás herramientas.',
                        timer: 2000,
                        showConfirmButton: false
                    });
                } else {
                    Swal.fire('Certificado Caducado', 'El certificado ya no es válido.', 'error');
                }
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.message : "Error de conexión";
                Swal.fire('Error de Validación', msg, 'error');
            }
        });
    });

    // Cerrar Sesión
    $('#btnRemoveAuth').on('click', function() {
        globalCerFile = null;
        globalKeyFile = null;
        globalPassword = "";
        $('#globalAuthForm')[0].reset();
        $('#auth-success-alert').slideUp();
        $('#globalAuthForm').slideDown();
        Swal.fire({
            icon: 'info',
            title: 'Sesión Cerrada',
            text: 'Tus credenciales han sido removidas de la memoria.',
            timer: 1500,
            showConfirmButton: false
        });
    });

    // Formulario de Consulta de UUID
    $('#uuidForm').on('submit', function(e) {
        e.preventDefault();

        if (!isAuthActive()) {
            showAuthRequiredAlert();
            return;
        }

        var formData = new FormData(this);
        formData.append('cer_file', globalCerFile);
        formData.append('key_file', globalKeyFile);
        formData.append('password', globalPassword);

        var btn = $('#btnUuidSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Consultando SAT...');
        $('#uuid-result').hide();

        $.ajax({
            url: '/api/check_uuid',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                var d = response.data;
                
                $('#ur-uuid').text(d.uuid);
                $('#ur-fecha').text(d.fecha_consulta || new Date().toLocaleString());
                
                var alertBox = $('#uuid-alert');
                alertBox.removeClass('alert-success alert-danger alert-warning');
                
                if (d.estado_sat === 'Vigente') {
                    alertBox.addClass('alert-success');
                    $('#ur-estado').html('<i class="fas fa-check-circle"></i> Estado SAT: VIGENTE');
                    $('#uuid-details').show();
                    $('#ur-mensaje').hide();
                    $('#ur-cancelable').text(d.es_cancelable);
                    $('#ur-estadocanc').text(d.estado_cancelacion);
                } else if (d.estado_sat === 'Cancelado') {
                    alertBox.addClass('alert-danger');
                    $('#ur-estado').html('<i class="fas fa-times-circle"></i> Estado SAT: CANCELADO');
                    $('#uuid-details').show();
                    $('#ur-mensaje').hide();
                    $('#ur-cancelable').text(d.es_cancelable);
                    $('#ur-estadocanc').text(d.estado_cancelacion);
                } else {
                    alertBox.addClass('alert-warning');
                    $('#ur-estado').html('<i class="fas fa-exclamation-triangle"></i> NO ENCONTRADO');
                    $('#uuid-details').hide();
                    $('#ur-mensaje').text(d.mensaje).show();
                }
                
                $('#uuid-result').slideDown();
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error de conexión con el servidor SAT";
                Swal.fire('Error de Consulta', msg, 'error');
            }
        });
    });

    // Formulario de Generación de PDF
    $('#pdfForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnPdfSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin"></i> Procesando XML...');
        $('#pdf-result').hide();

        $.ajax({
            url: '/api/generate_pdf',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                $('#pdf-download-link').attr('href', '/api/download_pdf/' + response.pdf_id);
                $('#pdf-result').slideDown();
                Swal.fire('Éxito', 'PDF generado correctamente', 'success');
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al procesar el archivo XML";
                Swal.fire('Error', msg, 'error');
            }
        });
    });

    // Formulario Validador XML
    $('#xmlValForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnXmlValSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin"></i> Validando...');
        $('#xml-val-result').hide();
        $('#xml-val-checks').empty();

        $.ajax({
            url: '/api/validate_xml',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                
                var alertBox = $('#xml-val-alert');
                alertBox.removeClass('alert-success alert-danger');
                if (response.is_valid) {
                    alertBox.addClass('alert-success').html('<strong><i class="fas fa-check-circle"></i> XML Válido:</strong> ' + response.message);
                } else {
                    alertBox.addClass('alert-danger').html('<strong><i class="fas fa-times-circle"></i> XML Inválido:</strong> ' + response.message);
                }
                
                response.checks.forEach(function(check) {
                    var icon = check.valido ? '<i class="fas fa-check text-success"></i>' : '<i class="fas fa-times text-danger"></i>';
                    var item = `<li class="list-group-item d-flex justify-content-between align-items-center">
                                    <span>${icon} ${check.regla}</span>
                                    <span class="badge bg-${check.valido ? 'success' : 'danger'} rounded-pill">${check.valido ? 'OK' : 'Fallo'}</span>
                                </li>`;
                    $('#xml-val-checks').append(item);
                });
                
                $('#xml-val-result').slideDown();
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                Swal.fire('Error', 'Ocurrió un problema al validar el XML.', 'error');
            }
        });
    });

    // Formulario Extractor de Conceptos
    $('#extractForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnExtractSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin"></i> Extrayendo...');

        // Usar fetch para manejar la descarga del archivo (AJAX normal no maneja bien descargas binarias/blob)
        fetch('/api/extract_concepts', {
            method: 'POST',
            body: formData
        })
        .then(response => {
            if (!response.ok) {
                return response.json().then(err => { throw new Error(err.error || 'Error en la extracción'); });
            }
            
            // Extraer nombre del archivo del header Content-Disposition
            var filename = 'Conceptos_Extraidos.csv';
            var disposition = response.headers.get('Content-Disposition');
            if (disposition && disposition.indexOf('attachment') !== -1) {
                var filenameRegex = /filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/;
                var matches = filenameRegex.exec(disposition);
                if (matches != null && matches[1]) { 
                    filename = matches[1].replace(/['"]/g, '');
                }
            }

            return response.blob().then(blob => ({ blob, filename }));
        })
        .then(({blob, filename}) => {
            btn.prop('disabled', false).html(originalText);
            
            // Crear un enlace temporal para forzar la descarga
            var url = window.URL.createObjectURL(blob);
            var a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
            
            Swal.fire('¡Éxito!', 'Los conceptos se extrajeron correctamente a un archivo CSV.', 'success');
        })
        .catch(error => {
            btn.prop('disabled', false).html(originalText);
            Swal.fire('Error', error.message, 'error');
        });
    });

    // Formulario Calculadora de Impuestos
    $('#taxForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnTaxSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Calculando...');
        $('#tax-result').hide();

        $.ajax({
            url: '/api/calculate_taxes',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                var d = response.data;
                
                const formatCur = (amount) => new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(amount);
                
                $('#tr-count').text(d.facturas_procesadas);
                $('#tr-subtotal').text(formatCur(d.subtotal));
                $('#tr-total').text(formatCur(d.total));
                
                // Sumar totales de traslados y retenciones
                var totTras = d.traslados.IVA + d.traslados.IEPS + d.traslados.ISR;
                var totRet = d.retenciones.IVA + d.retenciones.IEPS + d.retenciones.ISR;
                
                $('#tr-tot-traslados').text(formatCur(totTras));
                $('#tr-tot-retenidos').text(formatCur(totRet));
                
                // Desglose
                $('#tr-iva-tras').text(formatCur(d.traslados.IVA));
                $('#tr-ieps-tras').text(formatCur(d.traslados.IEPS));
                $('#tr-isr-tras').text(formatCur(d.traslados.ISR));
                
                $('#tr-iva-ret').text(formatCur(d.retenciones.IVA));
                $('#tr-ieps-ret').text(formatCur(d.retenciones.IEPS));
                $('#tr-isr-ret').text(formatCur(d.retenciones.ISR));
                
                $('#tax-result').slideDown();
                
                if(d.facturas_procesadas === 0) {
                     Swal.fire('Atención', 'No se encontraron facturas válidas para procesar.', 'warning');
                } else {
                     Swal.fire('¡Cálculo Terminado!', `Se procesaron ${d.facturas_procesadas} facturas.`, 'success');
                }
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al procesar los archivos";
                Swal.fire('Error', msg, 'error');
            }
        });
    });

    // Formulario Firma de PDF
    $('#signPdfForm').on('submit', function(e) {
        e.preventDefault();

        if (!isAuthActive()) {
            showAuthRequiredAlert();
            return;
        }

        var formData = new FormData(this);
        formData.append('cer_file', globalCerFile);
        formData.append('key_file', globalKeyFile);
        formData.append('password', globalPassword);

        var btn = $('#btnSignPdfSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Firmando...');
        $('#sign-pdf-result').hide();

        $.ajax({
            url: '/api/sign_pdf',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                $('#signed-pdf-download-link').attr('href', '/api/download_signed_pdf/' + response.file_id);
                $('#sign-pdf-result').slideDown();
                Swal.fire('Éxito', 'El documento PDF ha sido firmado digitalmente.', 'success');
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al firmar el documento";
                Swal.fire('Error', msg, 'error');
            }
        });
    });

    // Formulario Listas Negras (EFOS/EDOS)
    $('#efosForm').on('submit', function(e) {
        e.preventDefault();
        
        var rfc = $('#rfc_efos').val();
        var btn = $('#btnEfosSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Consultando Diario Oficial...');
        $('#efos-result').hide();
        $('#efos-details').hide();

        $.ajax({
            url: '/api/check_efos',
            type: 'POST',
            data: { rfc: rfc },
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                
                var alertBox = $('#efos-alert');
                alertBox.removeClass('alert-success alert-danger alert-warning');
                
                if (response.riesgo) {
                    alertBox.addClass('alert-danger');
                    $('#efos-status').html('<i class="fas fa-exclamation-triangle"></i> ¡ALERTA DE RIESGO!');
                    $('#efos-message').text('El RFC ingresado se encuentra en el listado del Art. 69-B (EFOS).');
                    
                    $('#efos-situacion').text(response.datos.situacion);
                    $('#efos-fecha').text(response.datos.fecha);
                    $('#efos-oficio').text(response.datos.oficio);
                    // Add nombre row if it doesn't exist
                    if($('#efos-nombre').length === 0) {
                        $('#efos-situacion').closest('tr').before('<tr><th class="bg-light w-25">Razón Social</th><td id="efos-nombre" class="fw-bold"></td></tr>');
                    }
                    $('#efos-nombre').text(response.datos.nombre);
                    
                    $('#efos-details').show();
                } else {
                    alertBox.addClass('alert-success');
                    $('#efos-status').html('<i class="fas fa-check-circle"></i> RFC Limpio');
                    $('#efos-message').text('No se encontraron registros de este RFC en las listas negras definitivas del SAT.');
                }
                
                $('#efos-result').slideDown();
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al consultar la base de datos";
                Swal.fire('Error', msg, 'error');
            }
        });
    });

    // Botón Constancia de Situación Fiscal
    $('#btnConstanciaSubmit').on('click', function(e) {
        e.preventDefault();

        if (!isAuthActive()) {
            showAuthRequiredAlert();
            return;
        }

        var btn = $(this);
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Conectando al SAT...');
        $('#constancia-result').hide();

        var formData = new FormData();
        formData.append('cer_file', globalCerFile);
        formData.append('key_file', globalKeyFile);
        formData.append('password', globalPassword);

        $.ajax({
            url: '/api/get_constancia',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                $('#constancia-download-link').attr('href', '/api/download_constancia/' + response.file_id);
                $('#constancia-result').slideDown();
                Swal.fire('¡Constancia Obtenida!', 'Tu documento ha sido generado con éxito.', 'success');
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al obtener la constancia";
                Swal.fire('Error de Conexión SAT', msg, 'error');
            }
        });
    });

    // Formulario Validador de RFC en Bloque
    $('#rfcBulkForm').on('submit', function(e) {
        e.preventDefault();
        
        var rfcList = $('#rfc_bulk_list').val().split(/[\n,]+/);
        var tbody = $('#rfc-bulk-table-body');
        tbody.empty();
        
        var btn = $('#btnRfcBulkSubmit');
        var originalText = btn.html();
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Validando...');
        
        // Simulación de validación (en un caso real esto iría al backend)
        setTimeout(function() {
            rfcList.forEach(function(rfc) {
                rfc = rfc.trim().toUpperCase();
                if (rfc === '') return;
                
                var isValid = /^[A-Z&Ñ]{3,4}[0-9]{6}[A-Z0-9]{3}$/.test(rfc);
                var tipo = rfc.length === 12 ? 'Moral' : (rfc.length === 13 ? 'Física' : 'Inválido');
                
                var statusBadge = isValid 
                    ? '<span class="badge bg-success">Estructura Válida</span>' 
                    : '<span class="badge bg-danger">Estructura Inválida</span>';
                    
                tbody.append(`
                    <tr>
                        <td class="fw-bold">${rfc}</td>
                        <td>${tipo}</td>
                        <td>${statusBadge}</td>
                    </tr>
                `);
            });
            
            $('#rfc-bulk-result').slideDown();
            btn.prop('disabled', false).html(originalText);
            Swal.fire('Completado', 'Se ha terminado de validar la lista de RFCs.', 'success');
        }, 800);
    });

    // Generador Carta Porte
    $('#cartaPorteForm').on('submit', function(e) {
        e.preventDefault();
        var btn = $('#btnCartaPorte');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Generando...');
        
        setTimeout(function() {
            btn.prop('disabled', false).html(originalText);
            Swal.fire({
                title: 'XML Generado (Simulación)',
                text: 'El borrador de la Carta Porte ha sido generado correctamente. En una implementación completa aquí se descargaría el archivo.',
                icon: 'success'
            });
        }, 1000);
    });

    // Validador de CSD
    $('#csdForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnCsdSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Analizando...');
        $('#csd-result').hide();

        $.ajax({
            url: '/api/analyze_csd',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                
                var alertBox = $('#csd-alert');
                alertBox.removeClass('alert-success alert-danger');
                if (response.valido) {
                    alertBox.addClass('alert-success').html('<strong><i class="fas fa-check-circle"></i> Certificado Vigente</strong>');
                } else {
                    alertBox.addClass('alert-danger').html('<strong><i class="fas fa-times-circle"></i> Certificado Vencido o Inválido</strong>');
                }
                
                $('#csd-rfc').text(response.rfc);
                $('#csd-nombre').text(response.nombre);
                $('#csd-desde').text(response.desde);
                $('#csd-hasta').text(response.hasta);
                
                $('#csd-result').slideDown();
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al analizar el certificado";
                Swal.fire('Error', msg, 'error');
            }
        });
    });

    // Visor de Nómina
    $('#nominaForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnNominaSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Procesando...');
        $('#nomina-result').hide();

        $.ajax({
            url: '/api/analyze_nomina',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                const formatCur = (amount) => new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(amount);
                
                $('#nom-percepciones').text(formatCur(response.percepciones));
                $('#nom-deducciones').text(formatCur(response.deducciones));
                $('#nom-neto').text(formatCur(response.neto));
                
                $('#nomina-result').slideDown();
                Swal.fire('¡Completado!', 'Se han sumado los recibos de nómina.', 'success');
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al procesar los archivos";
                Swal.fire('Error', msg, 'error');
            }
        });
    });

    // Conciliación de Facturas
    $('#conciliacionForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        formData.append('rfc', $('#conciliacion_rfc').val());
        var btn = $('#btnConciliacionSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Conciliando...');
        $('#conciliacion-result').hide();

        $.ajax({
            url: '/api/conciliar_facturas',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                const formatCur = (amount) => new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(amount);
                
                var total = response.ingresos + response.egresos;
                var pctIngresos = total > 0 ? (response.ingresos / total) * 100 : 50;
                var pctEgresos = total > 0 ? (response.egresos / total) * 100 : 50;
                
                $('#bar-ingresos').css('width', pctIngresos + '%').text('Ingresos: ' + formatCur(response.ingresos));
                $('#bar-egresos').css('width', pctEgresos + '%').text('Egresos: ' + formatCur(response.egresos));
                
                $('#conc-ingresos').text(formatCur(response.ingresos));
                $('#conc-egresos').text(formatCur(response.egresos));
                
                var balance = response.balance;
                $('#conc-balance').text(formatCur(balance));
                if (balance >= 0) {
                    $('#conc-balance').removeClass('bg-danger').addClass('bg-primary');
                } else {
                    $('#conc-balance').removeClass('bg-primary').addClass('bg-danger');
                }
                
                $('#conciliacion-result').slideDown();
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al conciliar los archivos";
                Swal.fire('Error', msg, 'error');
            }
        });
    });

    // Generador de DIOT
    $('#diotForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnDiotSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Generando...');

        fetch('/api/generate_diot', {
            method: 'POST',
            body: formData
        })
        .then(response => {
            if (!response.ok) {
                return response.json().then(err => { throw new Error(err.error || 'Error en la generación'); });
            }
            
            var filename = 'DIOT_Batch.txt';
            var disposition = response.headers.get('Content-Disposition');
            if (disposition && disposition.indexOf('attachment') !== -1) {
                var filenameRegex = /filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/;
                var matches = filenameRegex.exec(disposition);
                if (matches != null && matches[1]) { 
                    filename = matches[1].replace(/['"]/g, '');
                }
            }

            return response.blob().then(blob => ({ blob, filename }));
        })
        .then(({blob, filename}) => {
            btn.prop('disabled', false).html(originalText);
            
            var url = window.URL.createObjectURL(blob);
            var a = document.createElement('a');
            a.href = url;
            a.download = filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
            
            Swal.fire('¡Éxito!', 'Archivo TXT para la DIOT generado correctamente.', 'success');
        })
        .catch(error => {
            btn.prop('disabled', false).html(originalText);
            Swal.fire('Error', error.message, 'error');
        });
    });

    // Analizador de REP
    $('#repForm').on('submit', function(e) {
        e.preventDefault();
        var formData = new FormData(this);
        var btn = $('#btnRepSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Analizando...');
        $('#rep-result').hide();

        $.ajax({
            url: '/api/analyze_rep',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                
                $('#rep-version').text(response.version);
                
                var tbody = $('#rep-doctos-body');
                tbody.empty();
                
                if(response.doctos.length === 0) {
                     tbody.append('<tr><td colspan="5" class="text-center text-muted">No se encontraron documentos relacionados en este XML.</td></tr>');
                } else {
                    const formatCur = (amount) => new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(amount);
                    response.doctos.forEach(function(doc) {
                        tbody.append(`
                            <tr>
                                <td class="fw-bold text-primary" style="font-size: 0.85rem;">${doc.uuid}</td>
                                <td class="text-center">${doc.num_parcialidad}</td>
                                <td class="text-end">${formatCur(doc.saldo_ant)}</td>
                                <td class="text-end text-success fw-bold">${formatCur(doc.pagado)}</td>
                                <td class="text-end text-danger">${formatCur(doc.saldo_insoluto)}</td>
                            </tr>
                        `);
                    });
                }
                
                $('#rep-result').slideDown();
            },
            error: function(xhr) {
                btn.prop('disabled', false).html(originalText);
                var msg = xhr.responseJSON ? xhr.responseJSON.error : "Error al analizar el REP";
                Swal.fire('Error', msg, 'error');
            }
        });
    });

    // Buscador de Claves SAT
    $('#catalogForm').on('submit', function(e) {
        e.preventDefault();
        var query = $('#catalog_query').val();
        var btn = $('#btnCatalogSubmit');
        var originalText = btn.html();
        
        btn.prop('disabled', true).html('<i class="fas fa-spinner fa-spin"></i>');
        $('#catalog-result').hide();

        $.ajax({
            url: '/api/search_catalog',
            type: 'POST',
            data: { query: query },
            success: function(response) {
                btn.prop('disabled', false).html(originalText);
                
                var tbody = $('#catalog-body');
                tbody.empty();
                
                if(response.results.length === 0) {
                     tbody.append('<tr><td colspan="2" class="text-center text-muted">No se encontraron resultados para su búsqueda.</td></tr>');
                } else {
                    response.results.forEach(function(item) {
                        tbody.append(`
                            <tr>
                                <td class="fw-bold">${item.clave}</td>
                                <td>${item.descripcion}</td>
                            </tr>
                        `);
                    });
                }
                
                $('#catalog-result').slideDown();
            },
            error: function() {
                btn.prop('disabled', false).html(originalText);
                Swal.fire('Error', 'Error al consultar el catálogo.', 'error');
            }
        });
    });

    // Variable global para la gráfica
    var statusChart = null;
    var downloadHistory = [];

    // Inicializar tooltips de Bootstrap
    var tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    var tooltipList = tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });

    // Inicializar DataTables (español) con botones
    var table = $('#resultsTable').DataTable({
        language: {
            url: 'https://cdn.datatables.net/plug-ins/1.13.5/i18n/es-ES.json'
        },
        dom: '<"row"<"col-sm-12 col-md-6"B><"col-sm-12 col-md-6"f>>rt<"row"<"col-sm-12 col-md-5"i><"col-sm-12 col-md-7"p>>',
        buttons: [
            { extend: 'excel', className: 'btn btn-success btn-sm mb-2', text: '<i class="fas fa-file-excel"></i> Excel' },
            { extend: 'pdf', className: 'btn btn-danger btn-sm mb-2', text: '<i class="fas fa-file-pdf"></i> PDF' },
            { extend: 'csv', className: 'btn btn-info btn-sm mb-2 text-white', text: '<i class="fas fa-file-csv"></i> CSV' }
        ],
        columns: [
            { data: 'uuid' },
            { data: 'rfc_emisor' },
            { data: 'rfc_receptor' },
            { data: 'fecha' },
            { 
                data: 'total',
                render: $.fn.dataTable.render.number(',', '.', 2, '$')
            },
            { 
                data: 'estado',
                render: function(data, type, row) {
                    if (data === 'Vigente') {
                        return '<span class="badge bg-success">Vigente</span>';
                    } else if (data === 'Cancelado') {
                        return '<span class="badge bg-danger">Cancelado</span>';
                    }
                    return data;
                }
            },
            {
                data: 'file',
                render: function(data, type, row) {
                    if (row.status === 'error') {
                        return `<span class="text-danger" data-bs-toggle="tooltip" title="${row.error}">Error <i class="fas fa-exclamation-triangle"></i></span>`;
                    }
                    return `<a href="#" class="btn btn-sm btn-outline-primary"><i class="fas fa-download"></i> ${data}</a>`;
                }
            }
        ]
    });

    // Validar fechas (máximo 1 año) en cliente
    $('#downloadForm').on('submit', function(e) {
        e.preventDefault();
        
        if (!isAuthActive()) {
            showAuthRequiredAlert();
            return;
        }

        var startDate = new Date($('#start_date').val());
        var endDate = new Date($('#end_date').val());
        var timeDiff = Math.abs(endDate.getTime() - startDate.getTime());
        var diffDays = Math.ceil(timeDiff / (1000 * 3600 * 24));
        
        if (startDate > endDate) {
            Swal.fire('Error', 'Sugerencia: La fecha de inicio no puede ser posterior a la fecha final.', 'error');
            return;
        }
        
        if (diffDays > 365) {
            Swal.fire('Error', 'Sugerencia: El rango de fechas no puede exceder 1 año (365 días).', 'error');
            return;
        }

        var formData = new FormData(this);
        formData.append('cer_file', globalCerFile);
        formData.append('key_file', globalKeyFile);
        formData.append('password', globalPassword);
        
        $('#btnSubmit').prop('disabled', true).html('<i class="fas fa-spinner fa-spin me-2"></i> Conectando al SAT...');
        $('#progress-section').slideDown();
        $('#results-section').hide();
        $('#summary-section').hide();
        updateProgress(0, 'Iniciando conexión con los servidores del SAT...');
        table.clear().draw();

        $.ajax({
            url: '/api/start_download',
            type: 'POST',
            data: formData,
            contentType: false,
            processData: false,
            success: function(response) {
                var taskId = response.task_id;
                pollStatus(taskId);
            },
            error: function(xhr) {
                $('#btnSubmit').prop('disabled', false).html('<i class="fas fa-cloud-download-alt"></i> Iniciar Descarga');
                $('#progress-section').hide();
                var msg = "Ocurrió un error inesperado al conectar.";
                if (xhr.responseJSON && xhr.responseJSON.error) {
                    msg = xhr.responseJSON.error;
                }
                Swal.fire({
                    icon: 'error',
                    title: 'Error de Validación',
                    text: msg
                });
            }
        });
    });

    function updateProgress(percent, text) {
        $('#progress-bar').css('width', percent + '%').attr('aria-valuenow', percent).text(percent + '%');
        $('#progress-text').text(text);
    }

    function pollStatus(taskId) {
        var pollInterval = setInterval(function() {
            $.ajax({
                url: '/api/status/' + taskId,
                type: 'GET',
                success: function(response) {
                    if (response.status === 'running') {
                        var percent = response.progress || 0;
                        if (percent < 10) {
                            updateProgress(percent, `Autenticando con el Web Service del SAT...`);
                        } else if (percent < 30) {
                            updateProgress(percent, `Solicitando descarga de XMLs al SAT...`);
                        } else if (percent < 50) {
                            updateProgress(percent, `Verificando estado de la solicitud en el SAT...`);
                        } else {
                            updateProgress(percent, `Descargando y procesando: ${response.completed_count} de ${response.total} CFDIs...`);
                        }
                    } else if (response.status === 'completed') {
                        clearInterval(pollInterval);
                        updateProgress(100, '¡Descarga completada!');
                        $('#progress-bar').removeClass('progress-bar-animated');
                        
                        // Llenar tabla
                        table.clear().rows.add(response.results).draw();
                        
                        var successCount = response.results.filter(r => r.status === 'success').length;
                        var errorCount = response.results.filter(r => r.status === 'error').length;
                        
                        // Calcular y mostrar resumen
                        var montoVigentes = 0;
                        var montoCancelados = 0;
                        var totalDocs = response.results.length;

                        response.results.forEach(function(item) {
                            if (item.estado === 'Vigente') {
                                montoVigentes += parseFloat(item.total) || 0;
                            } else if (item.estado === 'Cancelado') {
                                montoCancelados += parseFloat(item.total) || 0;
                            }
                        });

                        const formatCurrency = (amount) => {
                            return new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' }).format(amount);
                        };

                        $('#sum-total-docs').text(totalDocs);
                        $('#sum-monto-vigentes').text(formatCurrency(montoVigentes));
                        $('#sum-monto-cancelados').text(formatCurrency(montoCancelados));
                        $('#summary-section').slideDown();
                        
                        // Renderizar gráfica
                        var ctx = document.getElementById('statusChart').getContext('2d');
                        if (statusChart) {
                            statusChart.destroy();
                        }
                        statusChart = new Chart(ctx, {
                            type: 'doughnut',
                            data: {
                                labels: ['Vigentes', 'Cancelados'],
                                datasets: [{
                                    data: [montoVigentes, montoCancelados],
                                    backgroundColor: ['#198754', '#dc3545'],
                                    hoverBackgroundColor: ['#146c43', '#b02a37']
                                }]
                            },
                            options: {
                                responsive: true,
                                maintainAspectRatio: false,
                                plugins: {
                                    legend: { position: 'bottom' },
                                    tooltip: {
                                        callbacks: {
                                            label: function(context) {
                                                var label = context.label || '';
                                                if (label) { label += ': '; }
                                                label += formatCurrency(context.raw);
                                                return label;
                                            }
                                        }
                                    }
                                }
                            }
                        });
                        
                        // Configurar y mostrar botón ZIP
                        if (successCount > 0) {
                            $('#btnDownloadZip').attr('href', '/api/download_zip/' + taskId).show();
                        } else {
                            $('#btnDownloadZip').hide();
                        }
                        
                        // Refrescar tooltips en la tabla
                        var tooltipTriggerList = [].slice.call(document.querySelectorAll('#resultsTable [data-bs-toggle="tooltip"]'));
                        var tooltipList = tooltipTriggerList.map(function (tooltipTriggerEl) {
                            return new bootstrap.Tooltip(tooltipTriggerEl);
                        });
                        
                        $('#results-section').slideDown();
                        $('#btnSubmit').prop('disabled', false).html('<i class="fas fa-cloud-download-alt"></i> Nueva Descarga');
                        
                        // Mostrar alerta de éxito
                        var htmlMsg = `Se procesaron ${response.total} documentos.<br>`;
                        if (errorCount > 0) {
                            htmlMsg += `<span class="text-danger">Errores: ${errorCount} (Revise los tooltips en la tabla)</span>`;
                            Swal.fire('Completado con advertencias', htmlMsg, 'warning');
                        } else {
                            htmlMsg += `<span class="text-success">Todos descargados correctamente.</span>`;
                            Swal.fire('¡Éxito!', htmlMsg, 'success');
                        }
                        
                        // Añadir al historial
                        var dateStr = new Date().toLocaleTimeString();
                        var historyItem = `<li class="list-group-item d-flex justify-content-between align-items-center">
                            <span><i class="fas fa-check-circle text-success"></i> ${dateStr} - ${response.total} CFDIs procesados (${montoVigentes > 0 ? 'Vigentes: ' + formatCurrency(montoVigentes) : 'Cancelados: ' + formatCurrency(montoCancelados)})</span>
                            ${successCount > 0 ? `<a href="/api/download_zip/${taskId}" class="btn btn-sm btn-outline-primary"><i class="fas fa-file-archive"></i> ZIP</a>` : ''}
                        </li>`;
                        $('#history-list').prepend(historyItem);
                        $('#history-section').slideDown();
                    } else if (response.status === 'error') {
                        clearInterval(pollInterval);
                        $('#btnSubmit').prop('disabled', false).html('<i class="fas fa-cloud-download-alt"></i> Nueva Descarga');
                        $('#progress-section').hide();
                        Swal.fire('Error del SAT', response.error || 'Ocurrió un error inesperado al conectar con el SAT.', 'error');
                    }
                },
                error: function() {
                    clearInterval(pollInterval);
                    $('#btnSubmit').prop('disabled', false).html('<i class="fas fa-cloud-download-alt"></i> Iniciar Descarga');
                    Swal.fire('Error', 'Se perdió la conexión con el servidor. Sugerencia: Verifique su red.', 'error');
                }
            });
        }, 1000); // Polling cada 1 segundo
    }
});