"""
data_pools.py — categories, brands, and prose fragments used by the seeder.

The fragments are composable building blocks (not templates). The seeder picks
4-6 from different pools per product and joins them with random transitions,
which produces enough lexical variety that vector search has real work to do.

Spanish text on purpose — the demo runs at MongoDB.local LATAM.
"""

# 15 categories with subcategories. Mix of electronics and home/personal goods,
# weighted toward things that plausibly answer the three demo queries.
CATEGORIES = {
    "Audio": [
        "Auriculares inalámbricos", "Auriculares con cable", "Auriculares deportivos",
        "Bocinas portátiles", "Bocinas para el hogar", "Soundbar",
    ],
    "Computación": [
        "Laptops", "Monitores", "Teclados", "Mouse", "Accesorios USB", "Webcams",
    ],
    "Oficina": [
        "Sillas ergonómicas", "Escritorios", "Lámparas de escritorio",
        "Organizadores", "Soportes para monitor", "Reposapiés",
    ],
    "Hogar inteligente": [
        "Iluminación inteligente", "Termostatos", "Sensores",
        "Enchufes inteligentes", "Cámaras de seguridad", "Asistentes de voz",
    ],
    "Cocina": [
        "Cafeteras", "Molinos de café", "Prensas francesas", "Tazas y termos",
        "Báscula de cocina", "Procesadores",
    ],
    "Deportes y outdoor": [
        "Calzado deportivo", "Mochilas técnicas", "Bidones y termos deportivos",
        "Smartwatches deportivos", "Accesorios para correr", "Indumentaria técnica",
    ],
    "Cuidado personal": [
        "Afeitadoras", "Cepillos eléctricos", "Secadoras de cabello",
        "Cuidado facial", "Aromaterapia", "Masajeadores",
    ],
    "Hogar": [
        "Textiles para cama", "Cortinas blackout", "Aspiradoras",
        "Humidificadores", "Purificadores de aire", "Plantas y maceteros",
    ],
    "Moda": [
        "Mochilas urbanas", "Carteras", "Cinturones", "Bolsas crossbody",
        "Accesorios de viaje", "Relojes casuales",
    ],
    "Gaming": [
        "Headsets", "Sillas gamer", "Controladores", "Mouse gaming",
        "Teclados mecánicos", "Pads",
    ],
    "Belleza": [
        "Skincare", "Maquillaje", "Fragancias", "Herramientas de styling",
        "Tratamientos capilares", "Kits regalo",
    ],
    "Mascotas": [
        "Camas y descanso", "Juguetes", "Comederos", "Transportadoras",
        "Higiene", "Accesorios para paseo",
    ],
    "Niños y bebés": [
        "Juguetes educativos", "Mobiliario infantil", "Higiene del bebé",
        "Alimentación", "Seguridad", "Ropa de cama infantil",
    ],
    "Iluminación": [
        "Lámparas de pie", "Lámparas de mesa", "Luces de ambiente",
        "Tiras LED", "Luminarias colgantes", "Velas y difusores",
    ],
    "Libros y papelería": [
        "Cuadernos", "Plumas y tintas", "Organizadores semanales",
        "Lectura", "Material creativo", "Stickers y washi",
    ],
}

# 30 fictitious brand names with a LATAM feel; deliberately not real companies.
BRANDS = [
    "Nuvella", "Coyolxa", "Brisol", "Antara Goods", "Mareo", "Vertix",
    "Loma & Co", "Hermano Bruno", "Mappa", "Sereno", "Carbo", "Norteño",
    "Solaria", "Patio Once", "Cusco Lab", "Aurora & Sons", "Mate Studio",
    "Bahía", "Quietude", "Roca", "Tlapa", "Hilo Negro", "Cumbre Studio",
    "Tindó", "Cima", "Litoral", "Cardumen", "Pampa", "Volcán", "Salar",
]

# Generic opening hooks — work across categories.
GENERIC_OPENINGS = [
    "Pensado para acompañarte en los días largos sin cansarte la vista ni el cuerpo.",
    "Una pieza discreta que se nota cuando empiezas a usarla todos los días.",
    "Hecho para resolver bien una cosa antes que muchas a medias.",
    "El detalle que cambia la forma en que usas tu espacio de trabajo.",
    "Una elección sólida para quien valora durar más que impresionar al inicio.",
    "Diseñado por gente que lo usa antes de venderlo.",
    "La diferencia entre comprar barato dos veces o comprar bien una vez.",
    "Una herramienta cotidiana que reduce fricción sin pedir atención.",
]

# Generic closers — emphasize value, durability, or audience without sales-y tone.
GENERIC_CLOSERS = [
    "Incluye garantía extendida y soporte en español.",
    "Empaque sin plásticos de un solo uso, fabricado bajo estándares responsables.",
    "Una compra que tiene sentido aun mirando el precio dos años después.",
    "Pensado para que dure más que el ciclo típico del producto.",
    "Material de origen rastreable y proceso auditado por terceros.",
    "Recomendado por nuestros equipos de servicio para clientes exigentes.",
]

# Use-case fragments grouped by theme. Important: these include WFH, sports, gifting
# language so the demo queries have real signal to match — but they're spread
# across many categories and never used as the whole description.
USE_CASES = {
    "wfh": [
        "Ideal para sesiones largas de trabajo desde casa sin que el cuello pague la factura al final del día.",
        "Resuelve el problema de pasarte ocho horas frente a la pantalla sin convertir tu casa en una oficina sin alma.",
        "Pensado para escritorios de departamento, donde el espacio importa y los cables sobran.",
        "Se integra al setup de home office sin pelearse con lo que ya tienes.",
        "Cómodo en jornadas largas — la diferencia se siente al cuarto día, no el primero.",
    ],
    "sport": [
        "Resistente a sudor, agua y golpes; pasa de una corrida en lluvia a una sesión de gym sin chistar.",
        "Sumergible hasta IPX7, así que la lluvia no es excusa para no salir a correr.",
        "Diseñado para entrenamientos al aire libre — visibilidad reducida no significa equipamiento reducido.",
        "Acompaña sesiones de cardio intensas sin moverse de lugar ni acumular humedad.",
        "Pensado para deportistas que no esperan que el equipo decida por el clima.",
    ],
    "coffee": [
        "Un compañero serio para quien empieza el día con el ritual del café antes que con el celular.",
        "Para quien aprendió a notar la diferencia entre café recién molido y café que perdió frescura el martes pasado.",
        "Pensado para hogares donde el café no es bebida — es un momento del día.",
        "Una pieza esperada por quien convierte el desayuno en su pausa más importante.",
        "Regalo certero para gente que ya cambió la cafetera de cápsulas por algo que vale la pena montar.",
    ],
    "gift": [
        "Funciona muy bien como regalo para quien ya tiene gustos formados y rechaza lo genérico.",
        "Una opción que se ve más cara de lo que costó — sin parecer barata.",
        "Empaque pensado para regalar tal como llega, sin tener que reenvolverlo.",
        "El tipo de regalo que la otra persona termina usando todos los días, no en ocasiones.",
    ],
    "everyday": [
        "El tipo de objeto que desaparece en el uso cotidiano hasta que dejas de tenerlo.",
        "Cumple la función básica con un cuidado que se siente en los detalles, no en el marketing.",
        "Hecho para uso continuo, no para vitrina ni foto de unboxing.",
        "Un objeto que envejece bien — al año se ve mejor que el primer día.",
    ],
}

# Category-specific feature fragments. 6-10 per category. Generated to feel
# natural in Spanish — vary in sentence shape so they don't read as templated.
CATEGORY_FEATURES = {
    "Audio": [
        "Drivers dinámicos de 40 mm con respuesta plana entre los 20 Hz y los 20 kHz.",
        "Cancelación activa de ruido híbrida con reducción de hasta 32 dB en frecuencias bajas.",
        "Autonomía de hasta 48 horas con el estuche de carga, 12 horas en uso continuo.",
        "Bluetooth 5.3 con codecs LDAC y aptX Adaptive — calidad de hi-res inalámbrica real.",
        "Modo transparencia configurable para escuchar el entorno sin quitarte los auriculares.",
        "Construcción con malla acústica reemplazable y banda de aluminio anodizado.",
        "Resistencia al agua IPX5 para sesiones de gimnasio y entrenamientos al aire libre.",
        "Carga rápida USB-C — diez minutos te dan cuatro horas de uso.",
        "Microfonía con tres MEMS y supresión de ruido para llamadas claras incluso en transporte.",
        "Sensores de proximidad que pausan la reproducción al quitártelos del oído.",
    ],
    "Computación": [
        "Panel IPS calibrado de fábrica con cobertura 99 % sRGB y Delta E menor a 2.",
        "Procesador eficiente con TDP de 28 W — todo el día de uso sin escuchar los ventiladores.",
        "Memoria unificada de alta velocidad con ancho de banda suficiente para edición fluida.",
        "Conectividad completa: HDMI 2.1, USB-C con DisplayPort, lector de tarjetas y Ethernet.",
        "Disipación pasiva en la mayoría de tareas; los ventiladores solo entran bajo carga sostenida.",
        "Chasis de aluminio mecanizado con bisagras probadas a 25 000 ciclos.",
        "Teclas de mecanismo silencioso con recorrido de 1.5 mm y retroiluminación en tres niveles.",
        "Webcam 1080p con compensación de luz automática para reuniones a contraluz.",
        "Batería de 86 Wh con 14-16 horas de uso real en oficina ligera.",
        "Sincronización vertical adaptativa hasta 144 Hz para trabajo creativo sin tearing.",
    ],
    "Oficina": [
        "Soporte lumbar ajustable en tres ejes — encaja en personas de 1.55 a 1.95 m.",
        "Estructura de aluminio fundido con pistón certificado clase 4.",
        "Apoyabrazos 4D con ajuste de altura, profundidad, ángulo y separación.",
        "Malla transpirable de alta densidad — ocho horas sin temperatura acumulada en la espalda.",
        "Inclinación sincronizada que sigue el ángulo del cuerpo sin trabarse en posiciones rígidas.",
        "Base de cinco patas con ruedas de uretano que respetan pisos de madera.",
        "Garantía estructural extendida a cinco años en armazón y mecanismos críticos.",
        "Diseño modular — componentes individuales reemplazables sin reemplazar el mueble entero.",
        "Acabado superficial mate que esconde marcas de uso cotidiano.",
        "Cumple norma BIFMA para uso intensivo de oficina y home office.",
    ],
    "Hogar inteligente": [
        "Integración nativa con Matter, Apple Home, Google Home y Amazon Alexa.",
        "Funciona en red local — sigue operando si la conexión a internet se cae.",
        "Procesamiento en el dispositivo, no en la nube — datos sensibles no salen de casa.",
        "Setup vía Bluetooth y QR — tres minutos del empaque al primer evento.",
        "Automatizaciones encadenadas con condicionales horarios y por presencia.",
        "Hub interno que comunica Zigbee 3.0 y Thread sin necesidad de bridge adicional.",
        "Reportes mensuales de consumo energético con desglose por dispositivo.",
        "Encriptado AES-256 punto a punto y rotación automática de certificados.",
        "Soporte para escenas programables y respuesta a sensores de movimiento de la misma red.",
        "Actualizaciones de firmware automáticas con opción de rollback si algo cambia el comportamiento.",
    ],
    "Cocina": [
        "Caldera de acero inoxidable 304 con regulación PID a ±1 °C.",
        "Molienda ajustable en 30 niveles, desde turco fino hasta prensa francesa gruesa.",
        "Filtro permanente de malla doble — recupera aceites esenciales que el papel retiene.",
        "Termorregulación automática que mantiene temperatura óptima durante 45 minutos sin recalentar.",
        "Boquilla vaporizadora con tres entradas — leche con microespuma estable para latte art.",
        "Bandeja de goteo desmontable apta para lavavajillas, sin componentes electrónicos cercanos.",
        "Display táctil con perfiles guardados por usuario — recordatorio del último ratio favorito.",
        "Aislamiento al vacío de doble pared — bebida caliente por seis horas, fría por doce.",
        "Programable para preparar antes de que te despiertes; preinfusión de 15 segundos incluida.",
        "Construcción sin BPA en todas las piezas en contacto con líquidos calientes.",
    ],
    "Deportes y outdoor": [
        "Mesh transpirable de doble capa con refuerzos en zonas de mayor desgaste.",
        "Suela con compuesto de retorno energético que reduce la fatiga en distancias largas.",
        "Caja de pie ancha — espacio para los dedos en hot weather sin perder soporte lateral.",
        "Tratamiento DWR sin PFAS — repele agua sin químicos persistentes en el ambiente.",
        "Membrana respirable de tres capas — protege de lluvia sin acumular humedad interna.",
        "Tirantes acolchados ajustables con liberación rápida para temperaturas cambiantes.",
        "Reflectividad 360° con detalles en costuras y logo — visible bajo luz baja.",
        "Bolsillo seco interno sellado con cierre TPU para llaves, tarjetas y celular.",
        "Probado en condiciones reales por atletas amateurs antes de salir a producción.",
        "Resistente a sudor con tratamiento antimicrobiano que retrasa olores hasta cinco usos.",
    ],
    "Cuidado personal": [
        "Cabezal magnético intercambiable con tres velocidades para distintos tipos de piel.",
        "Batería de litio con autonomía de 60 días tras una sola carga.",
        "Cerdas suaves importadas con punta redondeada — no agresivas con encías sensibles.",
        "Modo sensible con presión reducida automática para personas con encías inflamadas.",
        "Indicador de presión que advierte cuando aprietas demasiado.",
        "Resistente al agua para usar en la ducha sin preocuparte.",
        "Aceites esenciales en concentración terapéutica — lavanda, eucalipto y ylang ylang.",
        "Difusión por nebulización fría — preserva las propiedades del aceite sin calentarlo.",
        "Temporizador integrado con cuatro modos: continuo, intermitente, nocturno y silencioso.",
        "Diseño silencioso por debajo de 25 dB — apropiado para dormitorios.",
    ],
    "Hogar": [
        "Tejido de bambú orgánico con certificación Oeko-Tex en hilo y tinta.",
        "Densidad de 400 hilos por pulgada cuadrada — suaviza más con cada lavado.",
        "Filtro HEPA H13 que captura el 99.97 % de partículas mayores a 0.3 micrones.",
        "Sensor láser PM 2.5 con calibración cada 30 días automática.",
        "Mínimo nivel de ruido en modo silencioso, 22 dB — funciona toda la noche imperceptible.",
        "Depósito de agua de 5 litros — un llenado dura aproximadamente 30 horas.",
        "Apagado automático cuando el depósito se vacía o el ambiente alcanza el umbral.",
        "Filtración antibacteriana con luz UV-C aplicada solo durante el ciclo limpio.",
        "Material lavable a 60 °C que mantiene forma y color después de 50 lavados.",
        "Diseño compacto pensado para departamentos pequeños sin sacrificar capacidad.",
    ],
    "Moda": [
        "Cuero vegetal curtido sin cromo en pequeños lotes artesanales.",
        "Costuras a doble hilo en zonas de mayor tensión — refuerza puntos críticos.",
        "Bolsillos internos pensados para el flujo real del día: celular, llaves, audífonos, libreta.",
        "Cierre YKK Excella en colores que combinan con el cuerpo de la pieza.",
        "Forrado interior de algodón orgánico tejido en telar manual.",
        "Resistencia al agua sin perder transpiración — repelente sin convertirse en plástico.",
        "Hardware de latón sin recubrimiento — envejece con pátina propia con el uso.",
        "Compartimento dedicado para laptop hasta 16 pulgadas con espuma de baja densidad.",
        "Asa principal reforzada con remaches funcionales — soporta hasta 15 kg.",
        "Diseño sin género, talla única, ajustable a distintos tipos de cuerpo.",
    ],
    "Gaming": [
        "Sensor óptico de 26 000 DPI con polling rate de 1 000 Hz vía cable.",
        "Switches mecánicos lineales con tiempo de respuesta de 0.2 ms.",
        "Iluminación RGB por tecla configurable con perfiles guardados en hardware.",
        "Cable trenzado de fibra de paracord — flexible incluso después de seis meses.",
        "Skates de PTFE puro de grado virgen — deslizamiento sin fricción audible.",
        "Cancelación de ruido bidireccional para no molestar al equipo en chat.",
        "Drivers neodimio de 50 mm con tuning específico para footsteps en shooters.",
        "Latencia inalámbrica de 1 ms con dongle de 2.4 GHz dedicado.",
        "Estructura de carbono reforzado con asiento moldeado en frío para sesiones largas.",
        "Reposacabezas y cojín lumbar magnéticos — se quitan o ajustan sin herramientas.",
    ],
    "Belleza": [
        "Fórmula libre de parabenos, sulfatos y siliconas pesadas.",
        "Niacinamida al 5 % con péptidos biomiméticos para piel más uniforme.",
        "Pigmentación de alta carga — una capa cubre, dos rinden con buen acabado.",
        "Notas de salida cítricas, corazón floral, fondo amaderado — proyección moderada de 6-8 horas.",
        "Difusor de iones cerámicos para reducir frizz sin sobrecalentar el cabello.",
        "Tratamiento sin enjuague con extracto de café verde y vitamina E.",
        "Empaque recargable — la base dura años, solo cambias el refill.",
        "Probado dermatológicamente, sin testeo en animales en ningún paso del proceso.",
        "Acabado natural matte que no se asienta en líneas de expresión a lo largo del día.",
        "Kit curado por nuestro equipo de belleza para regalo a alguien que conoces bien.",
    ],
    "Mascotas": [
        "Espuma de memoria de alta densidad con funda lavable a máquina.",
        "Forma anatómica con borde elevado — perros y gatos que duermen acurrucados.",
        "Material resistente a uñas y mordidas — cinco años de garantía contra rasgaduras.",
        "Comedero antideslizante con altura ajustable según tamaño del animal.",
        "Sistema de liberación lenta — ideal para mascotas que comen demasiado rápido.",
        "Tela impermeabilizante por debajo evita que líquidos atraviesen al piso.",
        "Diseño plegable que cabe en mochila o portamascotas en viajes cortos.",
        "Material no tóxico certificado, incluso si la mascota muerde el juguete intensivamente.",
        "Arnés con cuatro puntos de ajuste — no se escapa ni asfixia.",
        "Reflectividad en zonas amplias para paseos a primera hora o al anochecer.",
    ],
    "Niños y bebés": [
        "Madera certificada FSC pintada con tintas a base de agua, atóxicas.",
        "Bordes redondeados sin esquinas vivas — diseñado para uso desde 18 meses.",
        "Estimula motricidad fina y coordinación ojo-mano sin pantallas.",
        "Material que resiste agua, baba y desinfectante sin perder color.",
        "Edad recomendada visible — no es regalo difícil de elegir.",
        "Diseño modular que crece con el niño desde los 2 hasta los 6 años.",
        "Lavable a máquina con todos los componentes textiles desarmables.",
        "Sistema antivuelco con base ancha — niños no pueden tumbarlo solo empujándolo.",
        "Materiales hipoalergénicos certificados para piel sensible de bebé.",
        "Sin partes pequeñas que puedan desprenderse — apto para menores de 3 años.",
    ],
    "Iluminación": [
        "Temperatura de color ajustable entre 2 200 K cálido y 6 500 K luz de día.",
        "Atenuación continua sin parpadeo perceptible — apta para personas con sensibilidad visual.",
        "Lúmenes calibrados para iluminación de tarea sin deslumbrar el monitor.",
        "Difusor de policarbonato satinado que reparte luz pareja en el espacio.",
        "Brazo articulado con cinco puntos de ajuste y memoria de posición.",
        "Pie con peso integrado — base estable incluso con el brazo completamente extendido.",
        "Consumo de 8 W con flujo equivalente a una halógena de 75 W.",
        "Vida útil estimada de 50 000 horas — más de una década en uso doméstico normal.",
        "Driver electrónico aislado térmicamente para evitar perder brillo con el calor.",
        "Acabado anodizado en gris pizarra, latón mate o blanco texturizado.",
    ],
    "Libros y papelería": [
        "Papel de 100 g/m² sin reverso visible — apto para fountain pen sin sangrado.",
        "Encuadernado cosido a mano por talleres artesanales en pequeñas tiradas.",
        "Tinta de origen vegetal con secado rápido y pigmento estable a la luz.",
        "Formato pensado para una semana por doble página — vista panorámica sin atajos.",
        "Cubierta tapa dura forrada en lino — resiste maletines, viajes, café derramado.",
        "Hojas perforadas micro-troquel — arrancables sin dejar borde visible.",
        "Sistema modular de hojas intercambiables con anillas de acero inoxidable.",
        "Stickers prediseñados para weekly planning, hábitos y gestión de proyectos pequeños.",
        "Marcador con cinta de raso doble — diferenciar tarea pendiente y página actual.",
        "Tinta sin olor químico — apto para personas sensibles al aroma de papelería nueva.",
    ],
}

# Adjectives used in product names — neutral, not hype.
NAME_ADJECTIVES = [
    "compacto", "premium", "esencial", "profesional", "pro", "ergonómico",
    "ultraligero", "minimalista", "modular", "clásico", "compacta", "premium",
    "esencial", "profesional", "pro", "ergonómica", "ultraligera", "minimalista",
    "modular", "clásica", "smart", "deluxe", "studio", "core", "edition",
]

# Connective phrases used to join sentences randomly in a description.
TRANSITIONS = ["", " ", "  ", "\n"]
