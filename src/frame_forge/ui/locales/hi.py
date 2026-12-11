"""Hindi translations for the desktop interface."""

MESSAGES: dict[str, str] = {
    "Language (after restart)": "भाषा (फिर से शुरू करने के बाद)",
    "Settings": "सेटिंग्स",
    "Send Before/After comparison (Split and Hold: Before) to virtual camera": (
        "पहले और बाद की तुलना (बँटा हुआ दृश्य या बटन दबाकर मूल दृश्य) वर्चुअल कैमरे पर भेजें"
    ),
    "Appearance && Language": "दिखावट && भाषा",
    "Language": "भाषा",
    "Restart required": "फिर से शुरू करना ज़रूरी है",
    "Restart now": "अभी फिर से शुरू करें",
    "Restart later": "बाद में फिर से शुरू करें",
    "Language saved. Restart Frame Forge now to apply the new interface language?": (
        "भाषा सहेज ली गई। नई इंटरफ़ेस भाषा लागू करने के लिए क्या Frame Forge को अभी फिर से शुरू करें?"
    ),
    "Color scheme": "रंग योजना",
    "System default": "सिस्टम की डिफ़ॉल्ट सेटिंग",
    "Light": "हल्की",
    "Dark": "गहरी",
    "Window && Storage": "विंडो && स्टोरेज",
    "Window size is saved automatically when closing Frame Forge.": (
        "Frame Forge बंद करने पर विंडो का आकार अपने आप सहेजा जाता है।"
    ),
    "Reset window size to default (1360 × 860)": "विंडो का डिफ़ॉल्ट आकार बहाल करें (1360 × 860)",
    "Config file: {path}": "कॉन्फ़िगरेशन फ़ाइल: {path}",
    "Sample recording duration": "नमूना रिकॉर्डिंग की अवधि",
    "freeze_glitch": "रुका हुआ फ़्रेम",
    "heavy_pixelation": "बहुत ज़्यादा पिक्सेलेशन",
    "artifact_storm": "तस्वीर में कई विकृतियाँ",
    "Activate": "चालू करें",
    "Set up virtual camera": "वर्चुअल कैमरा सेट अप करें",
    "Frame Forge could not open {device} for writing. Run this command in a terminal on the Linux host:": (
        "Frame Forge लिखने के लिए {device} खोल नहीं सका। Linux होस्ट के टर्मिनल में यह कमांड चलाएँ:"
    ),
    (
        "The setup asks before installing missing packages. It requests sudo to install packages, load or "
        "configure the kernel module, or grant access to the device."
    ): (
        "सेटअप छूटे हुए पैकेज इंस्टॉल करने से पहले अनुमति माँगता है। पैकेज इंस्टॉल करने, कर्नेल मॉड्यूल "
        "लोड या कॉन्फ़िगर करने या डिवाइस का ऐक्सेस देने के लिए sudo की अनुमति माँगी जाती है।"
    ),
    "After setup completes, select Activate again.": "सेटअप पूरा होने पर फिर से “चालू करें” चुनें।",
    (
        "After host setup, rerun the Frame Forge installer in Docker mode to recreate the container with the "
        "virtual camera device, then select Activate."
    ): (
        "होस्ट पर सेटअप पूरा होने के बाद Frame Forge का इंस्टॉलर फिर से Docker मोड में चलाएँ। इससे "
        "वर्चुअल कैमरा डिवाइस वाला कंटेनर दोबारा बनेगा। फिर “चालू करें” चुनें।"
    ),
    "Copy command": "कमांड कॉपी करें",
    "Close": "बंद करें",
    "Deactivate": "वर्चुअल कैमरा बंद करें",
    "Starting preview…": "पूर्वावलोकन शुरू हो रहा है…",
    "Save": "सहेजें",
    "Save As…": "इस नाम से सहेजें…",
    "Delete": "मिटाएँ",
    "Input source": "वीडियो स्रोत",
    "Live Camera": "लाइव कैमरा",
    "Sample Loop": "नमूना क्लिप लूप",
    "Choose clips…": "क्लिप चुनें…",
    "Record {seconds}s Sample": "{seconds} सेकंड की नमूना क्लिप रिकॉर्ड करें",
    "Preview": "पूर्वावलोकन",
    "Effect Preview": "इफ़ेक्ट का पूर्वावलोकन",
    "Split Before / After": "पहले और बाद के दृश्य साथ देखें",
    "Raw Source": "मूल दृश्य",
    "Mirror local preview": "स्थानीय पूर्वावलोकन को दर्पण की तरह दिखाएँ",
    "Mirror the preview only. Crop editing uses source coordinates.": (
        "दर्पण जैसा बदलाव सिर्फ़ पूर्वावलोकन पर लागू होता है। क्रॉप करते समय मूल तस्वीर के निर्देशांक "
        "इस्तेमाल होते हैं।"
    ),
    "Hold: Before": "मूल दृश्य के लिए दबाए रखें",
    "Press and hold to compare raw (Before) vs processed (After)": (
        "मूल दृश्य (पहले) और बदले हुए दृश्य (बाद) की तुलना करने के लिए दबाए रखें"
    ),
    "Edit Crop": "क्रॉप क्षेत्र बदलें",
    "Reset Crop": "क्रॉप हटाएँ",
    "Models && Setup": "मॉडल && सेटअप",
    "Enable pre-crop": "इफ़ेक्ट से पहले क्रॉप करें",
    "Lock 16:9 aspect ratio": "16:9 का अनुपात बनाए रखें",
    "Crop rectangle": "क्रॉप का आयताकार क्षेत्र",
    "Eye Contact": "नज़र कैमरे की ओर",
    "Allow natural lookaway": "स्वाभाविक रूप से नज़र हटाने दें",
    "Eye Contact strength": "नज़र सुधारने की तीव्रता",
    "Only while I am speaking (Mic Gate)": "सिर्फ़ जब मैं बोल रहा हूँ (Mic Gate)",
    "Refresh PipeWire microphones": "PipeWire माइक्रोफ़ोन की सूची रीफ़्रेश करें",
    "Mic Gate device": "बोलने की पहचान के लिए माइक्रोफ़ोन",
    "Mic: —": "माइक: —",
    "Microphone": "माइक्रोफ़ोन",
    "Mic threshold (dB)": "माइक का न्यूनतम स्तर (dB)",
    "Speaking hold": "बोलना रुकने के बाद की अवधि",
    "Alpha ramp": "इफ़ेक्ट के धीरे-धीरे बदलने की अवधि",
    "Background": "बैकग्राउंड",
    "Background Effect (Blur / Studio Dim)": "बैकग्राउंड इफ़ेक्ट (धुंधला / गहरा)",
    "Background mode": "बैकग्राउंड मोड",
    "Blur strength": "धुंधलेपन की तीव्रता",
    "Studio Dim darkness": "बैकग्राउंड कितना गहरा हो",
    "Fault simulation (Kaputt)": "खराब वीडियो की नकल (Kaputt)",
    "Fault mode": "खराबी का प्रकार",
    "Fault intensity": "खराबी की तीव्रता",
    "Effects": "इफ़ेक्ट",
    "NVIDIA AI Video Relighting (RTX VideoFX)": "NVIDIA AI से वीडियो की रोशनी में बदलाव (RTX VideoFX)",
    "Enable AI Video Relighting": "AI से वीडियो की रोशनी बदलें",
    "Environment HDRI": "परिवेश का HDRI",
    "Relight mix": "नई रोशनी का अनुपात",
    "Light angle (pan)": "रोशनी का क्षैतिज कोण",
    "Subject brightness": "मुख्य विषय की चमक",
    "Image Tune (Backlight, Color && Sharpness)": "तस्वीर में सुधार (पीछे की रोशनी, रंग && शार्पनेस)",
    "Enable Image Tune": "तस्वीर में सुधार चालू करें",
    "Shadow / Backlight lift": "छाया और पीछे से रोशनी वाले हिस्से उजले करें",
    "Color temp (Cool↔Warm)": "रंग का तापमान (ठंडा ↔ गर्म)",
    "Post-crop sharpen": "क्रॉप करने के बाद शार्पनेस बढ़ाएँ",
    "Restore AI Relighting && Image Tune Defaults": (
        "AI रोशनी && तस्वीर सुधार की डिफ़ॉल्ट सेटिंग्स बहाल करें"
    ),
    (
        "Turns off AI Relighting and Image Tune in the current preset.\nAI Relighting: Daylight "
        "(Glasshouse), 65% mix, 0° angle, 100% subject brightness.\nImage Tune: 0% shadow lift, 0 color "
        "temperature, 0% sharpening.\nCamera controls, other effects, crop and audio settings are kept."
    ): (
        "मौजूदा प्रीसेट में AI रोशनी और तस्वीर सुधार बंद कर देता है।\nAI रोशनी: दिन की रोशनी (ग्रीनहाउस), "
        "65% मिश्रण, 0° कोण, मुख्य विषय की चमक 100%।\nतस्वीर सुधार: छाया की चमक 0%, रंग का तापमान 0, "
        "शार्पनेस 0%।\nकैमरा नियंत्रण, बाकी इफ़ेक्ट, क्रॉप और ऑडियो सेटिंग्स बनी रहती हैं।"
    ),
    "Lighting && Color": "रोशनी && रंग",
    "Refresh physical V4L2 webcams": "V4L2 वेबकैम की सूची रीफ़्रेश करें",
    "Camera device": "कैमरा डिवाइस",
    "USB Auto-Reconnect Watchdog": "USB कैमरा अपने आप फिर से कनेक्ट करें",
    "Apply 30 FPS Profile": "30 FPS प्रोफ़ाइल लागू करें",
    "Camera (V4L2)": "कैमरा (V4L2)",
    "Manual (1)": "मैन्युअल (1)",
    "Aperture Priority (3)": "अपर्चर प्राथमिकता (3)",
    "Switch EasyEffects presets": "EasyEffects के प्रीसेट बदलें",
    "Output preset": "आउटपुट प्रीसेट",
    "Input preset": "इनपुट प्रीसेट",
    "Host EasyEffects not reachable inside container.": (
        "कंटेनर से होस्ट पर चल रहे EasyEffects से संपर्क नहीं हो सका।"
    ),
    "Switch default audio devices": "डिफ़ॉल्ट ऑडियो डिवाइस बदलें",
    "Changes the system-wide PipeWire output. Sample Loop clips are silent video.": (
        "पूरे सिस्टम का PipeWire आउटपुट बदलता है। बार-बार चलने वाली नमूना क्लिप में आवाज़ नहीं होती।"
    ),
    "System default speaker / headset (PipeWire)": "सिस्टम का डिफ़ॉल्ट स्पीकर / हेडसेट (PipeWire)",
    "Input device": "इनपुट डिवाइस",
    "Refresh audio choices": "ऑडियो विकल्प रीफ़्रेश करें",
    "Apply audio hooks now": "ऑडियो सेटिंग्स अभी लागू करें",
    "Audio && Device Hooks": "ऑडियो && डिवाइस सेटिंग्स",
    "System Default Microphone": "सिस्टम का डिफ़ॉल्ट माइक्रोफ़ोन",
    " (default)": " (डिफ़ॉल्ट)",
    "Auto-detect USB webcam": "USB वेबकैम की अपने आप पहचान करें",
    "Choose sample clips": "नमूना क्लिप चुनें",
    "Play selected clips in the order shown": "चुनी गई क्लिप इसी क्रम में चलाएँ",
    "Select all": "सभी चुनें",
    "Sample folder is empty. Record a sample first.": (
        "नमूना क्लिप का फ़ोल्डर खाली है। पहले एक क्लिप रिकॉर्ड करें।"
    ),
    "Save Preset As": "प्रीसेट नए नाम से सहेजें",
    "Preset name": "प्रीसेट का नाम",
    "Saved: {path}": "सहेजा गया: {path}",
    "Recording failed: {error}": "रिकॉर्डिंग विफल: {error}",
    "Recording… {percent}%": "रिकॉर्डिंग जारी है… {percent}%",
    "NVIDIA AI Video Relighting": "NVIDIA AI से वीडियो की रोशनी में बदलाव",
    "VideoFX, TensorRT MODNet or CPU background model": "VideoFX, TensorRT MODNet या CPU बैकग्राउंड मॉडल",
    "VideoFX relighting": "VideoFX से रोशनी",
    "Requires {requirement}. Open Models & Setup.": "{requirement} ज़रूरी है। “मॉडल & सेटअप” खोलें।",
    "{title} · see Models && Setup": "{title} · मॉडल && सेटअप देखें",
    "No physical camera detected. Connect a USB camera or select Sample Loop.": (
        "कोई भौतिक कैमरा नहीं मिला। USB कैमरा कनेक्ट करें या “नमूना क्लिप लूप” चुनें।"
    ),
    "Eye {eye} · Blur {blur} · Relight {relight} · VCam {vcam}": (
        "नज़र {eye} · धुंधलापन {blur} · रोशनी {relight} · वर्चुअल कैमरा {vcam}"
    ),
    "ready": "तैयार",
    "off": "बंद",
    "ACTIVE": "चालू",
    "inactive": "निष्क्रिय",
    "SPEAKING": "बोल रहे हैं",
    "quiet": "शांत",
    "Waiting for video…": "वीडियो की प्रतीक्षा है…",
    "BEFORE": "पहले",
    "AFTER": "बाद में",
    "BEFORE (RAW)": "पहले (मूल)",
    "Cancel setup": "सेटअप रद्द करें",
    "Stop waiting": "इंतज़ार बंद करें",
    "Setup script missing from this installation.": "इस इंस्टॉलेशन में सेटअप स्क्रिप्ट मौजूद नहीं है।",
    "Built-in without downloads: Camera preview, Pre-Crop, Image Tune & Fault simulation.": (
        "बिना डाउनलोड के उपलब्ध: कैमरे का पूर्वावलोकन, इफ़ेक्ट से पहले क्रॉप, तस्वीर में सुधार & खराब "
        "वीडियो की नकल।"
    ),
    "Standard / CPU Pack (No NVIDIA GPU or key needed)": (
        "स्टैंडर्ड / CPU पैक (NVIDIA GPU या कुंजी की ज़रूरत नहीं)"
    ),
    "NVIDIA RTX Studio Pack": "NVIDIA RTX स्टूडियो पैक",
    "NVIDIA RTX Studio Pack ({gpu})": "NVIDIA RTX स्टूडियो पैक ({gpu})",
    "Status:": "स्थिति:",
    "Effects:": "इफ़ेक्ट:",
    "Requires:": "ज़रूरतें:",
    "Background Blur & Studio Dim on CPU": "CPU पर बैकग्राउंड ब्लर & स्टूडियो डिमिंग",
    "Eye Contact, fast GPU Background & AI Video Relighting": (
        "नज़र कैमरे की ओर, तेज़ GPU बैकग्राउंड इफ़ेक्ट & AI वीडियो की रोशनी"
    ),
    "Docker + free NGC Catalog key": "Docker + NGC Catalog की मुफ़्त कुंजी",
    "NGC API key:": "NGC API कुंजी:",
    "Leave blank to use saved key": "सहेजी गई कुंजी इस्तेमाल करने के लिए खाली छोड़ें",
    "Download CPU Background Model": "CPU बैकग्राउंड मॉडल डाउनलोड करें",
    "Verify CPU Background Model": "CPU बैकग्राउंड मॉडल की जाँच करें",
    "Download / Verify NVIDIA Studio Pack": "NVIDIA स्टूडियो पैक डाउनलोड करें / जाँचें",
    "Restart Frame Forge now": "Frame Forge को अभी फिर से शुरू करें",
    (
        "Not available on this device (no supported NVIDIA RTX GPU detected). Use the Standard / CPU Pack "
        "above for background effects."
    ): (
        "इस डिवाइस पर उपलब्ध नहीं है (कोई समर्थित NVIDIA RTX GPU नहीं मिला)। बैकग्राउंड इफ़ेक्ट के लिए "
        "ऊपर दिया स्टैंडर्ड / CPU पैक इस्तेमाल करें।"
    ),
    "Installed (GPU preferred)": "इंस्टॉल है (GPU को प्राथमिकता)",
    "Installed · verify model": "इंस्टॉल है · मॉडल की जाँच करें",
    "Not installed · ~6 MB download": "इंस्टॉल नहीं है · लगभग 6 MB का डाउनलोड",
    "Ready · Eye Contact, GPU Background & AI Relighting active": (
        "तैयार · नज़र सुधार, GPU बैकग्राउंड इफ़ेक्ट & AI रोशनी चालू हैं"
    ),
    "Run GPU setup from the host launcher": "होस्ट लॉन्चर से GPU का सेटअप चलाएँ",
    "Eye Contact: {eye} · GPU Background: {background} · AI Relighting: {relighting}": (
        "नज़र सुधार: {eye} · GPU बैकग्राउंड: {background} · AI रोशनी: {relighting}"
    ),
    "missing": "मौजूद नहीं",
    "Not installed": "इंस्टॉल नहीं है",
    "Show setup log": "सेटअप लॉग दिखाएँ",
    "Hide setup log": "सेटअप लॉग छिपाएँ",
    (
        "CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right "
        "away."
    ): "CPU बैकग्राउंड मॉडल तैयार है। “इफ़ेक्ट” टैब में बैकग्राउंड को अभी धुंधला या गहरा कर सकते हैं।",
    "CPU background model verified but could not be loaded.": (
        "CPU बैकग्राउंड मॉडल की जाँच पूरी हुई, लेकिन उसे लोड नहीं किया जा सका।"
    ),
    "NVIDIA Studio models verified. Restart Frame Forge to activate the effects.": (
        "NVIDIA स्टूडियो मॉडल की जाँच पूरी हुई। इफ़ेक्ट चालू करने के लिए Frame Forge फिर से शुरू करें।"
    ),
    (
        "NVIDIA Studio models are verified. Restart Frame Forge now to activate Eye Contact, GPU Background "
        "and AI Relighting?"
    ): (
        "NVIDIA स्टूडियो मॉडल की जाँच पूरी हुई। नज़र सुधार, GPU बैकग्राउंड इफ़ेक्ट और AI रोशनी चालू करने "
        "के लिए क्या Frame Forge को अभी फिर से शुरू करें?"
    ),
    "Ready on CPU": "CPU पर तैयार",
    "Checking the CPU background model…": "CPU बैकग्राउंड मॉडल की जाँच हो रही है…",
    "Downloading the CPU background model…": "CPU बैकग्राउंड मॉडल डाउनलोड हो रहा है…",
    "Verifying and saving the CPU background model…": (
        "CPU बैकग्राउंड मॉडल की जाँच करके उसे सहेजा जा रहा है…"
    ),
    "Could not save NGC key: {error}": "NGC कुंजी सहेजी नहीं जा सकी: {error}",
    "Checking NVIDIA files. Downloads and model builds can take several minutes.": (
        "NVIDIA फ़ाइलों की जाँच हो रही है। डाउनलोड और मॉडल तैयार करने में कुछ मिनट लग सकते हैं।"
    ),
    "Stopping setup…": "सेटअप बंद हो रहा है…",
    "Could not start setup: ": "सेटअप शुरू नहीं हो सका: ",
    "Files verified.": "फ़ाइलों की जाँच पूरी हुई।",
    "CPU background model verified. Frame Forge is using your GPU for the Background Effect.": (
        "CPU बैकग्राउंड मॉडल की जाँच पूरी हुई। Frame Forge बैकग्राउंड इफ़ेक्ट के लिए आपके GPU का "
        "इस्तेमाल कर रहा है।"
    ),
    "Setup canceled. You can try again.": "सेटअप रद्द हो गया। आप फिर से कोशिश कर सकते हैं।",
    "Stopped waiting. Setup may still be running on the host.": (
        "इंतज़ार बंद कर दिया गया। होस्ट पर सेटअप अभी भी चल रहा हो सकता है।"
    ),
    "Setup failed (exit {code}). See the setup log for details.": (
        "सेटअप विफल (एग्ज़िट कोड {code})। जानकारी के लिए सेटअप लॉग देखें।"
    ),
    "Bokeh Blur": "बोकेह धुंधलापन",
    "Studio Dim (Dark + Blur)": "स्टूडियो इफ़ेक्ट (गहरा + धुंधला)",
    "Warm Studio (Wooden)": "गर्म स्टूडियो प्रकाश (लकड़ी)",
    "Daylight (Glasshouse)": "दिन की रोशनी (ग्रीनहाउस)",
    "Soft Lounge (Indoor)": "लाउंज की हल्की रोशनी (अंदर)",
    "Outdoor Golden Sky": "बाहर का सुनहरा आसमान",
    "Warm Night Street": "सड़क की गर्म रोशनी (रात)",
    "Add Poly Haven HDRI": "Poly Haven HDRI जोड़ें",
    "Asset ID or polyhaven.com/a/… link": "एसेट ID या polyhaven.com/a/… लिंक",
    "Fetch HDRI…": "HDRI प्राप्त करें…",
    (
        "CC0 HDRIs powered by <a href=\"https://polyhaven.com\">Poly Haven</a>"
    ): (
        "<a href=\"https://polyhaven.com\">Poly Haven</a> द्वारा संचालित CC0 HDRI"
    ),
    "Poly Haven HDRI": "Poly Haven HDRI",
    (
        "Enter a Poly Haven HDRI ID (for example studio_small_09) or link first."
    ): (
        "पहले कोई Poly Haven HDRI ID (उदाहरण के लिए studio_small_09) या लिंक दर्ज करें।"
    ),
    (
        "This HDRI is already installed locally and has been selected: {name}"
    ): (
        "यह HDRI पहले से ही स्थानीय रूप से इंस्टॉल है और चुन लिया गया है: {name}"
    ),
    (
        "Download HDRI \"{name}\" ({resolution}) from Poly Haven (CC0)?\n\nDownload size: {mib} MiB ({bytes} bytes)"
    ): (
        "Poly Haven (CC0) से HDRI \"{name}\" ({resolution}) डाउनलोड करें?\n\nडाउनलोड आकार: {mib} MiB ({bytes} बाइट्स)"
    ),
    (
        "Could not download Poly Haven HDRI:\n{error}"
    ): (
        "Poly Haven HDRI डाउनलोड नहीं किया जा सका:\n{error}"
    ),
}
