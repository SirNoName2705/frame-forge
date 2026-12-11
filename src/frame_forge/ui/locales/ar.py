"""Arabic translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "اللغة (بعد إعادة التشغيل)",
    "Settings": "الإعدادات",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "إرسال مقارنة قبل المعالجة وبعدها (تقسيم الصورة وعرض الأصل عند الضغط المطوّل) إلى الكاميرا الافتراضية"
    ),
    "Appearance && Language": "المظهر && اللغة",
    "Language": "اللغة",
    "Restart required": "يلزم إعادة التشغيل",
    "Restart now": "إعادة التشغيل الآن",
    "Restart later": "إعادة التشغيل لاحقًا",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "تم حفظ اللغة. هل تريد إعادة تشغيل Frame Forge الآن لتطبيق لغة الواجهة الجديدة؟"
    ),
    "Color scheme": "نظام الألوان",
    "System default": "الإعداد الافتراضي للنظام",
    "Light": "فاتح",
    "Dark": "داكن",
    "Window && Storage": "النافذة && التخزين",
    "Window size is saved automatically when closing Frame Forge.": "يُحفظ حجم النافذة تلقائيًا عند إغلاق Frame Forge.",
    "Reset window size to default (1360 × 860)": "استعادة حجم النافذة الافتراضي (1360 × 860)",
    "Config file: {path}": "ملف الإعدادات: {path}",
    "Sample recording duration": "مدة تسجيل المقطع",
    "freeze_glitch": "تجمّد الصورة",
    "heavy_pixelation": "بكسلة شديدة",
    "artifact_storm": "تشوّهات كثيفة في الصورة",
    "Activate": "تفعيل",
    "Set up virtual camera": "إعداد الكاميرا الافتراضية",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "تعذّر على Frame Forge فتح {device} للكتابة. شغّل هذا الأمر في طرفية على مضيف Linux:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "يطلب برنامج الإعداد موافقتك قبل تثبيت الحزم الناقصة. ويطلب صلاحيات sudo لتثبيت الحزم، "
        "أو تحميل وحدة النواة أو ضبطها، أو منح الإذن بالوصول إلى الجهاز."
    ),
    "After setup completes, select Activate again.": "بعد اكتمال الإعداد، اختر «تفعيل» مجددًا.",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "بعد الإعداد على المضيف، أعد تشغيل مثبّت Frame Forge في وضع Docker لإعادة إنشاء الحاوية مع جهاز "
        "الكاميرا الافتراضية، ثم اختر «تفعيل»."
    ),
    "Copy command": "نسخ الأمر",
    "Close": "إغلاق",
    "Deactivate": "إيقاف التفعيل",
    "Starting preview…": "جارٍ بدء المعاينة…",
    "Save": "حفظ",
    "Save As…": "حفظ باسم…",
    "Delete": "حذف",
    "Input source": "مصدر الإدخال",
    "Live Camera": "الكاميرا المباشرة",
    "Sample Loop": "تشغيل المقاطع في حلقة",
    "Choose clips…": "اختيار المقاطع…",
    "Record {seconds}s Sample": "تسجيل مقطع لمدة {seconds} ث",
    "Preview": "معاينة",
    "Effect Preview": "معاينة التأثيرات",
    "Split Before / After": "تقسيم الصورة للمقارنة قبل / بعد",
    "Raw Source": "الصورة الأصلية",
    "Mirror local preview": "عكس المعاينة المحلية أفقيًا",
    "Mirror the preview only. Crop editing uses source coordinates.": (
        "يعكس المعاينة فقط. يستخدم تعديل الاقتصاص إحداثيات الصورة الأصلية."
    ),
    "Hold: Before": "اضغط مطوّلًا لعرض الأصل",
    "Press and hold to compare raw (Before) vs processed (After)": (
        "اضغط مطوّلًا لمقارنة الصورة الأصلية قبل المعالجة بالصورة الناتجة بعدها"
    ),
    "Edit Crop": "تعديل الاقتصاص",
    "Reset Crop": "إعادة ضبط الاقتصاص",
    "Models && Setup": "النماذج && الإعداد",
    "Enable pre-crop": "تفعيل الاقتصاص المسبق",
    "Lock 16:9 aspect ratio": "تثبيت نسبة العرض إلى الارتفاع عند 16:9",
    "Crop rectangle": "مستطيل الاقتصاص",
    "Eye Contact": "التواصل البصري",
    "Allow natural lookaway": "السماح بتحويل النظر بشكل طبيعي",
    "Eye Contact strength": "قوة تصحيح اتجاه النظر",
    "Only while I am speaking (Mic Gate)": "أثناء حديثي فقط (رصد الصوت بالميكروفون)",
    "Refresh PipeWire microphones": "تحديث قائمة ميكروفونات PipeWire",
    "Mic Gate device": "ميكروفون رصد الكلام",
    "Mic: —": "الميكروفون: —",
    "Microphone": "الميكروفون",
    "Mic threshold (dB)": "عتبة الميكروفون (dB)",
    "Speaking hold": "مدة الاستمرار بعد توقف الكلام",
    "Alpha ramp": "مدة التدرّج في تطبيق التأثير",
    "Background": "الخلفية",
    "Background Effect (Blur / Studio Dim)": "تأثير الخلفية (تمويه / تعتيم الاستوديو)",
    "Background mode": "وضع الخلفية",
    "Blur strength": "شدة التمويه",
    "Studio Dim darkness": "شدة تعتيم الاستوديو",
    "Fault simulation (Kaputt)": "محاكاة الأعطال (Kaputt)",
    "Fault mode": "نوع العطل",
    "Fault intensity": "شدة العطل",
    "Effects": "التأثيرات",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "إعادة إضاءة الفيديو بالذكاء الاصطناعي من NVIDIA (RTX VideoFX)",
    "Enable AI Video Relighting": "تفعيل إعادة إضاءة الفيديو بالذكاء الاصطناعي",
    "Environment HDRI": "بيئة الإضاءة HDRI",
    "Relight mix": "نسبة مزج الإضاءة",
    "Light angle (pan)": "زاوية الإضاءة الأفقية",
    "Subject brightness": "سطوع العنصر الرئيسي",
    "Image Tune (Backlight, Color && Sharpness)": "ضبط الصورة (الإضاءة الخلفية واللون && الحدة)",
    "Enable Image Tune": "تفعيل ضبط الصورة",
    "Shadow / Backlight lift": "تفتيح الظلال عند الإضاءة الخلفية",
    "Color temp (Cool↔Warm)": "حرارة اللون (بارد ↔ دافئ)",
    "Post-crop sharpen": "زيادة الحدة بعد الاقتصاص",
    "Restore AI Relighting && Image Tune Defaults": "استعادة الإعدادات الافتراضية لإعادة الإضاءة && ضبط الصورة",
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "يوقف إعادة الإضاءة بالذكاء الاصطناعي وضبط الصورة في الإعداد المسبق الحالي.\nإعادة الإضاءة: ضوء "
        "النهار (بيت زجاجي)، نسبة المزج 65%، زاوية الإضاءة 0°، وسطوع العنصر الرئيسي 100%.\nضبط الصورة: "
        "تفتيح الظلال 0%، حرارة اللون 0، وزيادة الحدة 0%.\nتبقى عناصر التحكم في الكاميرا والتأثيرات "
        "الأخرى والاقتصاص وإعدادات الصوت كما هي."
    ),
    "Lighting && Color": "الإضاءة && اللون",
    "Refresh physical V4L2 webcams": "تحديث قائمة كاميرات الويب الفعلية عبر V4L2",
    "Camera device": "جهاز الكاميرا",
    "USB Auto-Reconnect Watchdog": "إعادة توصيل كاميرا USB تلقائيًا",
    "Apply 30 FPS Profile": "تطبيق ملف 30 FPS",
    "Camera (V4L2)": "الكاميرا (V4L2)",
    "Manual (1)": "يدوي (1)",
    "Aperture Priority (3)": "أولوية فتحة العدسة (3)",
    "Switch EasyEffects presets": "تبديل إعدادات EasyEffects المسبقة",
    "Output preset": "إعداد الإخراج المسبق",
    "Input preset": "إعداد الإدخال المسبق",
    "Host EasyEffects not reachable inside container.": "يتعذّر الوصول إلى EasyEffects على المضيف من داخل الحاوية.",
    "Switch default audio devices": "تبديل أجهزة الصوت الافتراضية",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "يغيّر مخرج PipeWire على مستوى النظام. تُشغّل المقاطع في الحلقة بلا صوت."
    ),
    "System default speaker / headset (PipeWire)": "مكبر الصوت / سماعة الرأس الافتراضية للنظام (PipeWire)",
    "Input device": "جهاز الإدخال",
    "Refresh audio choices": "تحديث خيارات الصوت",
    "Apply audio hooks now": "تطبيق إعدادات الصوت الآن",
    "Audio && Device Hooks": "الصوت && الأجهزة",
    "System Default Microphone": "الميكروفون الافتراضي للنظام",
    " (default)": " (افتراضي)",
    "Auto-detect USB webcam": "اكتشاف كاميرا ويب USB تلقائيًا",
    "Choose sample clips": "اختيار مقاطع تجريبية",
    "Play selected clips in the order shown": "تشغيل المقاطع المحددة بالترتيب المعروض",
    "Select all": "تحديد الكل",
    "Sample folder is empty. Record a sample first.": "مجلد المقاطع فارغ. سجّل مقطعًا أولًا.",
    "Save Preset As": "حفظ الإعداد المسبق باسم",
    "Preset name": "اسم الإعداد المسبق",
    "Saved: {path}": "تم الحفظ: {path}",
    "Recording failed: {error}": "تعذّر التسجيل: {error}",
    "Recording… {percent}%": "جارٍ التسجيل… {percent}%",
    "NVIDIA AI Video Relighting": "إعادة إضاءة الفيديو بالذكاء الاصطناعي من NVIDIA",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX أو TensorRT MODNet أو نموذج الخلفية على CPU",
    "VideoFX relighting": "إعادة الإضاءة عبر VideoFX",
    "Requires {requirement}. Open Models & Setup.": "يتطلب {requirement}. افتح «النماذج & الإعداد».",
    "{title} · see Models && Setup": "{title} · راجع «النماذج && الإعداد»",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "لم تُكتشف كاميرا فعلية. وصّل كاميرا USB أو اختر «تشغيل المقاطع في حلقة»."
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "التواصل البصري {eye} · التمويه {blur} · إعادة الإضاءة {relight} · الكاميرا الافتراضية {vcam}"
    ),
    "ready": "جاهز",
    "off": "متوقف",
    "ACTIVE": "نشط",
    "inactive": "غير نشط",
    "SPEAKING": "حديث جارٍ",
    "quiet": "صمت",
    "Waiting for video…": "في انتظار صورة الفيديو…",
    "BEFORE": "قبل المعالجة",
    "AFTER": "بعد المعالجة",
    "BEFORE (RAW)": "قبل المعالجة (الأصل)",
    "Cancel setup": "إلغاء الإعداد",
    "Stop waiting": "إيقاف الانتظار",
    "Setup script missing from this installation.": "البرنامج النصي للإعداد مفقود من هذا التثبيت.",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "ميزات مدمجة بلا تنزيل: معاينة الكاميرا والاقتصاص المسبق وضبط الصورة & محاكاة الأعطال."
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": "الحزمة القياسية / CPU (لا تتطلب وحدة NVIDIA GPU أو مفتاحًا)",
    "NVIDIA RTX Studio Pack": "حزمة NVIDIA RTX Studio",
    "NVIDIA RTX Studio Pack ({gpu})": "حزمة NVIDIA RTX Studio ({gpu})",
    "Status:": "الحالة:",
    "Effects:": "التأثيرات:",
    "Requires:": "المتطلبات:",
    "Background Blur & Studio Dim on CPU": "تمويه الخلفية & تعتيم الاستوديو على CPU",
    "Eye Contact, fast GPU Background & AI Video Relighting": (
        "التواصل البصري وتأثيرات الخلفية السريعة عبر GPU & إعادة إضاءة الفيديو بالذكاء الاصطناعي"
    ),
    "Docker + free NGC Catalog key": "Docker + مفتاح مجاني لـ NGC Catalog",
    "NGC API key:": "مفتاح NGC API:",
    "Leave blank to use saved key": "اترك الحقل فارغًا لاستخدام المفتاح المحفوظ",
    "Download CPU Background Model": "تنزيل نموذج الخلفية لمعالج CPU",
    "Verify CPU Background Model": "التحقق من نموذج الخلفية لمعالج CPU",
    "Download / Verify NVIDIA Studio Pack": "تنزيل حزمة NVIDIA Studio / التحقق منها",
    "Restart Frame Forge now": "إعادة تشغيل Frame Forge الآن",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "غير متاح على هذا الجهاز (لم تُكتشف وحدة NVIDIA RTX GPU مدعومة). "
        "استخدم الحزمة القياسية / CPU أعلاه لتأثيرات الخلفية."
    ),
    "Installed (GPU preferred)": "مثبّت (الأولوية لـ GPU)",
    "Installed · verify model": "مثبّت · تحقّق من النموذج",
    "Not installed · ~6 MB download": "غير مثبّت · حجم التنزيل نحو 6 MB",
    "Ready · Eye Contact, GPU Background & AI Relighting active": (
        "جاهز · التواصل البصري وتأثيرات الخلفية عبر GPU & إعادة الإضاءة بالذكاء الاصطناعي قيد التشغيل"
    ),
    "Run GPU setup from the host launcher": "شغّل إعداد GPU من مشغّل التطبيق على المضيف",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "التواصل البصري: {eye} · الخلفية عبر GPU: {background} · إعادة الإضاءة بالذكاء الاصطناعي: {relighting}"
    ),
    "missing": "مفقود",
    "Not installed": "غير مثبّت",
    "Show setup log": "عرض سجل الإعداد",
    "Hide setup log": "إخفاء سجل الإعداد",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): (
        "نموذج الخلفية لمعالج CPU جاهز. يمكنك الآن تفعيل تمويه الخلفية أو تعتيم الاستوديو في تبويب «التأثيرات»."
    ),
    "CPU background model verified but could not be loaded.": (
        "تم التحقق من نموذج الخلفية لمعالج CPU، لكن تعذّر تحميله."
    ),
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "تم التحقق من نماذج NVIDIA Studio. أعد تشغيل Frame Forge لتفعيل التأثيرات."
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "تم التحقق من نماذج NVIDIA Studio. هل تريد إعادة تشغيل Frame Forge الآن لتفعيل التواصل البصري "
        "وتأثيرات الخلفية عبر GPU وإعادة الإضاءة بالذكاء الاصطناعي؟"
    ),
    "Ready on CPU": "جاهز على CPU",
    "Checking the CPU background model…": "جارٍ فحص نموذج الخلفية لمعالج CPU…",
    "Downloading the CPU background model…": "جارٍ تنزيل نموذج الخلفية لمعالج CPU…",
    "Verifying and saving the CPU background model…": "جارٍ التحقق من نموذج الخلفية لمعالج CPU وحفظه…",
    "Could not save NGC key: {error}": "تعذّر حفظ مفتاح NGC: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "جارٍ فحص ملفات NVIDIA. قد يستغرق التنزيل وبناء النماذج عدة دقائق."
    ),
    "Stopping setup…": "جارٍ إيقاف الإعداد…",
    "Could not start setup: ": "تعذّر بدء الإعداد: ",
    "Files verified.": "تم التحقق من الملفات.",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "تم التحقق من نموذج الخلفية لمعالج CPU. يستخدم Frame Forge وحدة GPU لتأثير الخلفية."
    ),
    "Setup canceled. You can try again.": "أُلغي الإعداد. يمكنك المحاولة مجددًا.",
    "Stopped waiting. Setup may still be running on the host.": "توقف الانتظار. قد يستمر الإعداد على المضيف.",
    "Setup failed (exit {code}). See the setup log for details.": "فشل الإعداد (رمز الخروج {code}). راجع سجل الإعداد للتفاصيل.",
    "Bokeh Blur": "تمويه بوكيه",
    "Studio Dim (Dark + Blur)": "تعتيم الاستوديو (تعتيم + تمويه)",
    "Warm Studio (Wooden)": "استوديو دافئ (خشبي)",
    "Daylight (Glasshouse)": "ضوء النهار (بيت زجاجي)",
    "Soft Lounge (Indoor)": "إضاءة ناعمة في الصالة (داخلية)",
    "Outdoor Golden Sky": "سماء ذهبية في الهواء الطلق",
    "Warm Night Street": "إضاءة شارع دافئة ليلًا",
    "Add Poly Haven HDRI": "إضافة HDRI من Poly Haven",
    "Asset ID or polyhaven.com/a/… link": "معرّف المورد أو رابط polyhaven.com/a/…",
    "Fetch HDRI…": "جلب HDRI…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "بيئات HDRI بترخيص CC0 مقدمة من <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ),
    "Poly Haven HDRI": "Poly Haven HDRI",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "أدخل أولاً معرّف HDRI من Poly Haven (مثل studio_small_09) أو رابطاً."
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "ملف HDRI هذا مثبت محلياً بالفعل وقد تم تحديده: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "هل تريد تنزيل HDRI \"{name}\" ({resolution}) من Poly Haven (CC0)؟\n\nحجم التنزيل: {mib} ميغابايت ({bytes} بايت)"
    ),
    "Could not download Poly Haven HDRI:\n{error}": "تعذّر تنزيل HDRI من Poly Haven:\n{error}",
}
