"""
VOXA – installer texts in all 14 VOXA languages.

Usage (from release.bat):
    python tools/installer_texts.py <project folder>

Writes
    build/installer_texts.iss   [CustomMessages] for every installer language (default: English)
    build/license/<code>.txt    licence page: short summary in that language + the English GPL text
Uses lang/<code>.json (language names, Edge note), LICENSE.txt and – if present –
Installer/VoicePacks/v1/voice_packs.json (download sizes). Python standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LANGS = ["en", "de", "fr", "es", "it", "pt", "nl", "pl", "ru", "tr", "zh", "ja", "ko", "ar"]
DECIMAL_COMMA = {"de", "fr", "es", "it", "pt", "nl", "pl", "ru", "tr"}
RECOMMENDED = ("de_piper", "de_kokoro", "en_kokoro")
ENGINE_OF = {"de_kokoro": "Kokoro (Thorsten)", "en_kokoro": "Kokoro"}   # everything else: Piper
LANG_OF = {"de_piper": "de", "de_kokoro": "de", "en_piper": "en", "en_kokoro": "en"}

# keys: TypeRecommended, TypeAll, TypeOnline, TypeCustom, CompProgram, CompVoices, EdgeSubtitle,
#       EdgeClosing, DeleteUserData ({gb} = download size, %1 = data folder, %n = line break)
T = {
"en": ["Recommended: German and English offline voices (approx. {gb} GB download)",
       "All offline voices (approx. {gb} GB download)",
       "Online voices only (Edge) – no download",
       "Custom installation",
       "VOXA (program)",
       "Offline voices – downloaded from sunjindou.de",
       "Please read before using VOXA.",
       "You use the Edge voices at your own responsibility. VOXA shows this note again whenever you select the Edge voices.",
       "Do you also want to delete your personal VOXA data?%n%nThis includes settings (including a saved ElevenLabs key), pronunciation dictionary, cache, downloaded voices and logs in:%n%1%n%nYour generated audiobooks are not affected."],
"de": ["Empfohlen: deutsche und englische Offline-Stimmen (ca. {gb} GB Download)",
       "Alle Offline-Stimmen (ca. {gb} GB Download)",
       "Nur Online-Stimmen (Edge) – kein Download",
       "Benutzerdefinierte Installation",
       "VOXA (Programm)",
       "Offline-Stimmen – werden von sunjindou.de heruntergeladen",
       "Bitte vor der Nutzung von VOXA lesen.",
       "Die Nutzung der Edge-Stimmen erfolgt auf eigene Verantwortung. VOXA zeigt diesen Hinweis jedes Mal, wenn du die Edge-Stimmen auswählst.",
       "Sollen auch Ihre persönlichen VOXA-Daten gelöscht werden?%n%nDazu gehören Einstellungen (inkl. gespeichertem ElevenLabs-Schlüssel), Aussprache-Wörterbuch, Zwischenspeicher, selbst geladene Stimmen und Protokolle in:%n%1%n%nIhre erzeugten Hörbücher sind davon nicht betroffen."],
"fr": ["Recommandé : voix hors ligne allemandes et anglaises (env. {gb} Go à télécharger)",
       "Toutes les voix hors ligne (env. {gb} Go à télécharger)",
       "Voix en ligne uniquement (Edge) – aucun téléchargement",
       "Installation personnalisée",
       "VOXA (programme)",
       "Voix hors ligne – téléchargées depuis sunjindou.de",
       "À lire avant d'utiliser VOXA.",
       "Vous utilisez les voix Edge sous votre propre responsabilité. VOXA affiche à nouveau cette remarque chaque fois que vous sélectionnez les voix Edge.",
       "Voulez-vous également supprimer vos données personnelles VOXA ?%n%nCela comprend les paramètres (y compris une clé ElevenLabs enregistrée), le dictionnaire de prononciation, le cache, les voix téléchargées et les journaux dans :%n%1%n%nVos livres audio générés ne sont pas concernés."],
"es": ["Recomendado: voces sin conexión en alemán e inglés (aprox. {gb} GB de descarga)",
       "Todas las voces sin conexión (aprox. {gb} GB de descarga)",
       "Solo voces en línea (Edge): sin descarga",
       "Instalación personalizada",
       "VOXA (programa)",
       "Voces sin conexión: se descargan de sunjindou.de",
       "Léalo antes de usar VOXA.",
       "El uso de las voces de Edge es bajo su propia responsabilidad. VOXA vuelve a mostrar este aviso cada vez que selecciona las voces de Edge.",
       "¿Desea eliminar también sus datos personales de VOXA?%n%nIncluyen la configuración (incluida una clave de ElevenLabs guardada), el diccionario de pronunciación, la caché, las voces descargadas y los registros en:%n%1%n%nSus audiolibros generados no se verán afectados."],
"it": ["Consigliato: voci offline tedesche e inglesi (circa {gb} GB da scaricare)",
       "Tutte le voci offline (circa {gb} GB da scaricare)",
       "Solo voci online (Edge) – nessun download",
       "Installazione personalizzata",
       "VOXA (programma)",
       "Voci offline – scaricate da sunjindou.de",
       "Leggi prima di usare VOXA.",
       "Usi le voci Edge sotto la tua responsabilità. VOXA mostra di nuovo questo avviso ogni volta che selezioni le voci Edge.",
       "Vuoi eliminare anche i tuoi dati personali di VOXA?%n%nComprendono le impostazioni (inclusa una chiave ElevenLabs salvata), il dizionario di pronuncia, la cache, le voci scaricate e i log in:%n%1%n%nGli audiolibri che hai creato non vengono toccati."],
"pt": ["Recomendado: vozes offline em alemão e inglês (aprox. {gb} GB a transferir)",
       "Todas as vozes offline (aprox. {gb} GB a transferir)",
       "Apenas vozes online (Edge) – sem transferência",
       "Instalação personalizada",
       "VOXA (programa)",
       "Vozes offline – transferidas de sunjindou.de",
       "Leia antes de utilizar o VOXA.",
       "A utilização das vozes Edge é da sua responsabilidade. O VOXA volta a mostrar este aviso sempre que selecionar as vozes Edge.",
       "Pretende também eliminar os seus dados pessoais do VOXA?%n%nIncluem as definições (incluindo uma chave ElevenLabs guardada), o dicionário de pronúncia, a cache, as vozes transferidas e os registos em:%n%1%n%nOs audiolivros que criou não são afetados."],
"nl": ["Aanbevolen: Duitse en Engelse offline stemmen (ca. {gb} GB downloaden)",
       "Alle offline stemmen (ca. {gb} GB downloaden)",
       "Alleen onlinestemmen (Edge) – geen download",
       "Aangepaste installatie",
       "VOXA (programma)",
       "Offline stemmen – worden gedownload van sunjindou.de",
       "Lees dit voordat je VOXA gebruikt.",
       "Je gebruikt de Edge-stemmen op eigen verantwoordelijkheid. VOXA toont deze opmerking opnieuw telkens wanneer je de Edge-stemmen kiest.",
       "Wil je ook je persoonlijke VOXA-gegevens verwijderen?%n%nDaartoe behoren instellingen (inclusief een opgeslagen ElevenLabs-sleutel), het uitspraakwoordenboek, de cache, gedownloade stemmen en logbestanden in:%n%1%n%nJe gemaakte luisterboeken blijven behouden."],
"pl": ["Zalecane: niemieckie i angielskie głosy offline (ok. {gb} GB do pobrania)",
       "Wszystkie głosy offline (ok. {gb} GB do pobrania)",
       "Tylko głosy online (Edge) – bez pobierania",
       "Instalacja niestandardowa",
       "VOXA (program)",
       "Głosy offline – pobierane z sunjindou.de",
       "Przeczytaj przed użyciem VOXA.",
       "Korzystasz z głosów Edge na własną odpowiedzialność. VOXA pokazuje tę uwagę ponownie za każdym razem, gdy wybierzesz głosy Edge.",
       "Czy usunąć także Twoje osobiste dane VOXA?%n%nNależą do nich ustawienia (w tym zapisany klucz ElevenLabs), słownik wymowy, pamięć podręczna, pobrane głosy i dzienniki w:%n%1%n%nUtworzone przez Ciebie audiobooki nie zostaną usunięte."],
"ru": ["Рекомендуется: немецкие и английские офлайн-голоса (около {gb} ГБ для загрузки)",
       "Все офлайн-голоса (около {gb} ГБ для загрузки)",
       "Только онлайн-голоса (Edge) – без загрузки",
       "Выборочная установка",
       "VOXA (программа)",
       "Офлайн-голоса – загружаются с sunjindou.de",
       "Прочитайте перед использованием VOXA.",
       "Вы используете голоса Edge на свою ответственность. VOXA снова показывает это примечание каждый раз, когда вы выбираете голоса Edge.",
       "Удалить также ваши личные данные VOXA?%n%nК ним относятся настройки (включая сохранённый ключ ElevenLabs), словарь произношения, кэш, загруженные голоса и журналы в папке:%n%1%n%nСозданные вами аудиокниги не затрагиваются."],
"tr": ["Önerilen: Almanca ve İngilizce çevrimdışı sesler (yaklaşık {gb} GB indirme)",
       "Tüm çevrimdışı sesler (yaklaşık {gb} GB indirme)",
       "Yalnızca çevrimiçi sesler (Edge) – indirme yok",
       "Özel kurulum",
       "VOXA (program)",
       "Çevrimdışı sesler – sunjindou.de adresinden indirilir",
       "Lütfen VOXA'yı kullanmadan önce okuyun.",
       "Edge seslerini kendi sorumluluğunuzda kullanırsınız. VOXA, Edge seslerini her seçtiğinizde bu uyarıyı yeniden gösterir.",
       "Kişisel VOXA verileriniz de silinsin mi?%n%nBunlar şu klasördeki ayarları (kayıtlı bir ElevenLabs anahtarı dahil), telaffuz sözlüğünü, önbelleği, indirilen sesleri ve günlükleri kapsar:%n%1%n%nOluşturduğunuz sesli kitaplar etkilenmez."],
"zh": ["推荐：德语和英语离线语音（约 {gb} GB 下载）",
       "全部离线语音（约 {gb} GB 下载）",
       "仅在线语音（Edge）– 不下载",
       "自定义安装",
       "VOXA（程序）",
       "离线语音 – 从 sunjindou.de 下载",
       "使用 VOXA 前请阅读。",
       "使用 Edge 语音的责任由你自行承担。每次选择 Edge 语音时，VOXA 都会再次显示此提示。",
       "是否同时删除你的 VOXA 个人数据？%n%n包括以下文件夹中的设置（含已保存的 ElevenLabs 密钥）、发音词典、缓存、下载的语音和日志：%n%1%n%n你生成的有声书不受影响。"],
"ja": ["推奨：ドイツ語と英語のオフライン音声（約 {gb} GB のダウンロード）",
       "すべてのオフライン音声（約 {gb} GB のダウンロード）",
       "オンライン音声のみ（Edge）– ダウンロードなし",
       "カスタム インストール",
       "VOXA（プログラム）",
       "オフライン音声 – sunjindou.de からダウンロード",
       "VOXA を使用する前にお読みください。",
       "Edge 音声のご利用は自己責任となります。Edge 音声を選択するたびに、VOXA はこの注意を再度表示します。",
       "VOXA の個人データも削除しますか？%n%n次のフォルダーにある設定（保存された ElevenLabs キーを含む）、発音辞書、キャッシュ、ダウンロードした音声、ログが対象です：%n%1%n%n作成したオーディオブックは削除されません。"],
"ko": ["권장: 독일어 및 영어 오프라인 음성(약 {gb}GB 다운로드)",
       "모든 오프라인 음성(약 {gb}GB 다운로드)",
       "온라인 음성만(Edge) – 다운로드 없음",
       "사용자 지정 설치",
       "VOXA(프로그램)",
       "오프라인 음성 – sunjindou.de에서 다운로드",
       "VOXA를 사용하기 전에 읽어 주세요.",
       "Edge 음성의 사용 책임은 본인에게 있습니다. Edge 음성을 선택할 때마다 VOXA가 이 안내를 다시 표시합니다.",
       "VOXA 개인 데이터도 삭제하시겠습니까?%n%n다음 폴더의 설정(저장된 ElevenLabs 키 포함), 발음 사전, 캐시, 다운로드한 음성 및 로그가 포함됩니다:%n%1%n%n생성한 오디오북은 영향을 받지 않습니다."],
"ar": ["موصى به: أصوات ألمانية وإنجليزية دون اتصال (تنزيل بحجم {gb} غيغابايت تقريبًا)",
       "جميع الأصوات دون اتصال (تنزيل بحجم {gb} غيغابايت تقريبًا)",
       "الأصوات عبر الإنترنت فقط (Edge) – دون تنزيل",
       "تثبيت مخصص",
       "VOXA (البرنامج)",
       "أصوات دون اتصال – يتم تنزيلها من sunjindou.de",
       "يُرجى القراءة قبل استخدام VOXA.",
       "أنت تستخدم أصوات Edge على مسؤوليتك الخاصة. يعرض VOXA هذه الملاحظة مجددًا في كل مرة تختار فيها أصوات Edge.",
       "هل تريد أيضًا حذف بياناتك الشخصية في VOXA؟%n%nيشمل ذلك الإعدادات (بما فيها مفتاح ElevenLabs المحفوظ) وقاموس النطق وذاكرة التخزين المؤقت والأصوات التي تم تنزيلها والسجلات في:%n%1%n%nلن تتأثر الكتب الصوتية التي أنشأتها."],
}
KEYS = ["TypeRecommended", "TypeAll", "TypeOnline", "TypeCustom", "CompProgram", "CompVoices",
        "EdgeSubtitle", "EdgeClosing", "DeleteUserData"]

# licence page: short summary in the installer language, followed by the English GPL text
LICENSE_SUMMARY = {
"en": """VOXA – licence summary
VOXA is free software under the GNU General Public License, version 3 or (at your option) any later version.
In short: you may use VOXA for any purpose, share it and change it. If you pass VOXA on – changed or unchanged – you must do so under the same licence and make the source code available. VOXA comes without any warranty.
This summary is for information only; the English licence text below is legally binding.
The voices included or downloaded have their own licences (see VOICE-LICENSES.md); the Edge voices are an online service of Microsoft (see the note during setup).""",
"de": """VOXA – Lizenz in Kürze
VOXA ist freie Software unter der GNU General Public License, Version 3 oder (nach Ihrer Wahl) jeder späteren Version.
Kurz gesagt: Sie dürfen VOXA für jeden Zweck nutzen, weitergeben und verändern. Wer VOXA weitergibt – verändert oder unverändert –, muss das unter derselben Lizenz tun und den Quellcode zugänglich machen. VOXA wird ohne jede Gewährleistung bereitgestellt.
Diese Zusammenfassung dient nur der Information; rechtlich verbindlich ist der folgende englische Lizenztext.
Die mitgelieferten bzw. heruntergeladenen Stimmen haben eigene Lizenzen (siehe VOICE-LICENSES.md); die Edge-Stimmen sind ein Online-Dienst von Microsoft (siehe Hinweis während der Installation).""",
"fr": """VOXA – résumé de la licence
VOXA est un logiciel libre sous la licence publique générale GNU (GPL), version 3 ou (à votre choix) toute version ultérieure.
En bref : vous pouvez utiliser VOXA à toutes fins, le partager et le modifier. Si vous redistribuez VOXA – modifié ou non –, vous devez le faire sous la même licence et rendre le code source disponible. VOXA est fourni sans aucune garantie.
Ce résumé n'est donné qu'à titre d'information ; seul le texte anglais de la licence ci-dessous fait foi.
Les voix fournies ou téléchargées ont leurs propres licences (voir VOICE-LICENSES.md) ; les voix Edge sont un service en ligne de Microsoft (voir la remarque pendant l'installation).""",
"es": """VOXA – resumen de la licencia
VOXA es software libre bajo la Licencia Pública General de GNU, versión 3 o (a su elección) cualquier versión posterior.
En resumen: puede usar VOXA para cualquier fin, compartirlo y modificarlo. Si distribuye VOXA –modificado o no–, debe hacerlo bajo la misma licencia y poner a disposición el código fuente. VOXA se ofrece sin ninguna garantía.
Este resumen es solo informativo; el texto de la licencia en inglés que figura a continuación es el jurídicamente vinculante.
Las voces incluidas o descargadas tienen sus propias licencias (véase VOICE-LICENSES.md); las voces de Edge son un servicio en línea de Microsoft (véase el aviso durante la instalación).""",
"it": """VOXA – licenza in breve
VOXA è software libero distribuito con la GNU General Public License, versione 3 o (a tua scelta) qualsiasi versione successiva.
In breve: puoi usare VOXA per qualsiasi scopo, condividerlo e modificarlo. Se distribuisci VOXA – modificato o no – devi farlo con la stessa licenza e rendere disponibile il codice sorgente. VOXA è fornito senza alcuna garanzia.
Questo riassunto ha solo scopo informativo; fa fede il testo inglese della licenza riportato di seguito.
Le voci incluse o scaricate hanno licenze proprie (vedi VOICE-LICENSES.md); le voci Edge sono un servizio online di Microsoft (vedi l'avviso durante l'installazione).""",
"pt": """VOXA – resumo da licença
O VOXA é software livre ao abrigo da Licença Pública Geral GNU, versão 3 ou (à sua escolha) qualquer versão posterior.
Em resumo: pode utilizar o VOXA para qualquer fim, partilhá-lo e alterá-lo. Se distribuir o VOXA – alterado ou não –, tem de o fazer ao abrigo da mesma licença e disponibilizar o código-fonte. O VOXA é fornecido sem qualquer garantia.
Este resumo é apenas informativo; o texto da licença em inglês que se segue é o juridicamente vinculativo.
As vozes incluídas ou transferidas têm licenças próprias (ver VOICE-LICENSES.md); as vozes Edge são um serviço online da Microsoft (ver o aviso durante a instalação).""",
"nl": """VOXA – licentie in het kort
VOXA is vrije software onder de GNU General Public License, versie 3 of (naar keuze) elke latere versie.
Kort gezegd: je mag VOXA voor elk doel gebruiken, delen en aanpassen. Wie VOXA verspreidt – aangepast of niet – moet dat onder dezelfde licentie doen en de broncode beschikbaar stellen. VOXA wordt geleverd zonder enige garantie.
Deze samenvatting is alleen ter informatie; juridisch bindend is de Engelse licentietekst hieronder.
De meegeleverde of gedownloade stemmen hebben eigen licenties (zie VOICE-LICENSES.md); de Edge-stemmen zijn een onlinedienst van Microsoft (zie de opmerking tijdens de installatie).""",
"pl": """VOXA – licencja w skrócie
VOXA jest wolnym oprogramowaniem na licencji GNU General Public License w wersji 3 lub (według Twojego wyboru) dowolnej późniejszej.
W skrócie: możesz używać VOXA w dowolnym celu, udostępniać go i zmieniać. Jeśli przekazujesz VOXA dalej – zmieniony lub nie – musisz to robić na tej samej licencji i udostępnić kod źródłowy. VOXA jest dostarczany bez żadnej gwarancji.
To streszczenie ma charakter wyłącznie informacyjny; prawnie wiążący jest poniższy angielski tekst licencji.
Dołączone lub pobrane głosy mają własne licencje (zob. VOICE-LICENSES.md); głosy Edge są usługą online firmy Microsoft (zob. uwagę podczas instalacji).""",
"ru": """VOXA – кратко о лицензии
VOXA – свободное программное обеспечение по лицензии GNU General Public License версии 3 или (по вашему выбору) любой более поздней версии.
Кратко: вы можете использовать VOXA для любых целей, распространять и изменять его. Распространяя VOXA – с изменениями или без, – вы должны делать это на условиях той же лицензии и предоставлять исходный код. VOXA предоставляется без каких-либо гарантий.
Это краткое изложение носит лишь информационный характер; юридически обязывающим является приведённый ниже английский текст лицензии.
Входящие в комплект или загружаемые голоса имеют собственные лицензии (см. VOICE-LICENSES.md); голоса Edge – это онлайн-служба Microsoft (см. примечание во время установки).""",
"tr": """VOXA – kısaca lisans
VOXA, GNU Genel Kamu Lisansı sürüm 3 veya (tercihinize göre) daha sonraki herhangi bir sürümü kapsamında özgür bir yazılımdır.
Kısaca: VOXA'yı her amaçla kullanabilir, paylaşabilir ve değiştirebilirsiniz. VOXA'yı – değiştirilmiş ya da değiştirilmemiş – dağıtırsanız bunu aynı lisansla yapmalı ve kaynak kodunu erişilebilir kılmalısınız. VOXA hiçbir garanti olmaksızın sunulur.
Bu özet yalnızca bilgi amaçlıdır; hukuken bağlayıcı olan aşağıdaki İngilizce lisans metnidir.
Birlikte gelen veya indirilen seslerin kendi lisansları vardır (bkz. VOICE-LICENSES.md); Edge sesleri Microsoft'un çevrimiçi bir hizmetidir (bkz. kurulum sırasındaki uyarı).""",
"zh": """VOXA – 许可证摘要
VOXA 是自由软件，依据 GNU 通用公共许可证第 3 版或（由你选择）任何更高版本发布。
简而言之：你可以出于任何目的使用、分享和修改 VOXA。如果你分发 VOXA（无论是否修改），必须使用相同的许可证并提供源代码。VOXA 不附带任何担保。
本摘要仅供参考；具有法律约束力的是下面的英文许可证文本。
随附或下载的语音有各自的许可证（见 VOICE-LICENSES.md）；Edge 语音是 Microsoft 的在线服务（见安装过程中的提示）。""",
"ja": """VOXA – ライセンスの概要
VOXA は、GNU 一般公衆利用許諾書（GPL）バージョン 3 または（任意で）それ以降のバージョンに基づくフリーソフトウェアです。
要約：VOXA はあらゆる目的で使用、共有、変更できます。VOXA を配布する場合は（変更の有無にかかわらず）同じライセンスで配布し、ソースコードを入手可能にする必要があります。VOXA は一切の保証なしで提供されます。
この概要は情報提供のみを目的としています。法的拘束力を持つのは以下の英語のライセンス文です。
同梱またはダウンロードされる音声には個別のライセンスがあります（VOICE-LICENSES.md を参照）。Edge 音声は Microsoft のオンラインサービスです（インストール中の注意を参照）。""",
"ko": """VOXA – 라이선스 요약
VOXA는 GNU 일반 공중 사용 허가서(GPL) 버전 3 또는 (선택에 따라) 그 이후 버전에 따른 자유 소프트웨어입니다.
요약하면: VOXA를 어떤 목적으로든 사용, 공유, 수정할 수 있습니다. VOXA를 배포하는 경우(수정 여부와 관계없이) 같은 라이선스로 배포하고 소스 코드를 제공해야 합니다. VOXA는 어떠한 보증도 없이 제공됩니다.
이 요약은 참고용이며, 법적 구속력이 있는 것은 아래의 영어 라이선스 원문입니다.
포함되거나 다운로드되는 음성에는 각각의 라이선스가 있습니다(VOICE-LICENSES.md 참조). Edge 음성은 Microsoft의 온라인 서비스입니다(설치 중 안내 참조).""",
"ar": """VOXA – ملخص الترخيص
VOXA برنامج حر يخضع لرخصة جنو العمومية العامة (GPL)، الإصدار 3 أو (حسب اختيارك) أي إصدار لاحق.
باختصار: يمكنك استخدام VOXA لأي غرض ومشاركته وتعديله. إذا وزعت VOXA – معدلًا أو غير معدل – فيجب أن تفعل ذلك بموجب الترخيص نفسه وأن تتيح الشيفرة المصدرية. يُقدَّم VOXA دون أي ضمان.
هذا الملخص لأغراض إعلامية فقط؛ النص الإنجليزي للترخيص أدناه هو الملزم قانونيًا.
للأصوات المرفقة أو التي يتم تنزيلها تراخيصها الخاصة (انظر VOICE-LICENSES.md)؛ أصوات Edge خدمة عبر الإنترنت من Microsoft (انظر الملاحظة أثناء التثبيت).""",
}


def gb(nbytes: int, lang: str) -> str:
    s = f"{nbytes / 1e9:.1f}"
    return s.replace(".", ",") if lang in DECIMAL_COMMA else s


def msg(text: str) -> str:
    """Text for [CustomMessages]: one line, %n for line breaks."""
    return text.replace("\r", "").replace("\n", "%n")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    root = Path(sys.argv[1])
    build = root / "build"
    (build / "license").mkdir(parents=True, exist_ok=True)
    texts = {c: json.loads((root / "lang" / f"{c}.json").read_text(encoding="utf-8")) for c in LANGS}
    manifest = root / "Installer" / "VoicePacks" / "v1" / "voice_packs.json"
    packs = json.loads(manifest.read_text(encoding="utf-8"))["packs"] if manifest.exists() else []
    size = {p["component"]: p["zip_bytes"] for p in packs}
    total, rec = sum(size.values()), sum(size.get(c, 0) for c in RECOMMENDED)
    gpl = (root / "LICENSE.txt").read_text(encoding="utf-8")

    lines = ["; Generated by tools\\installer_texts.py – do not edit by hand.", "[CustomMessages]"]
    for code in LANGS:
        missing = set(KEYS) - set(range(len(T[code])))
        assert len(T[code]) == len(KEYS), (code, missing)
        values = dict(zip(KEYS, T[code]))
        for key in ("TypeRecommended", "TypeAll"):
            amount = rec if key == "TypeRecommended" else total
            values[key] = values[key].format(gb=gb(amount, code)) if amount else \
                re.sub(r"\s*[(（][^)）]*\{gb\}[^)）]*[)）]", "", values[key])
        notice = texts[code]["edge.notice_text"].split("\n\n")
        values["EdgeTitle"] = texts[code]["edge.notice_title"]
        values["EdgeText"] = "\n\n".join(notice[:3] + [values.pop("EdgeClosing")])
        for p in packs:
            lang = LANG_OF.get(p["component"], p["component"])
            name = texts[code].get(f"lang.{lang}", lang)
            engine = ENGINE_OF.get(p["component"], "Piper")
            values[f"Pack_{p['component']}"] = f"{name} – {engine}"   # Inno shows the size next to it
        prefix = "" if code == "en" else f"{code}."
        if code == "en":
            lines.append("; default for all languages (English) first – later entries win")
        lines += [f"{prefix}{k}={msg(v)}" for k, v in values.items()]
        # licence page
        (build / "license" / f"{code}.txt").write_text(
            LICENSE_SUMMARY[code].strip() + "\n\n" + "-" * 40 + "\n\n" + gpl, encoding="utf-8-sig")
    (build / "installer_texts.iss").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8-sig")
    print(f"installer texts: {len(LANGS)} languages, {len(packs)} voice packs -> {build}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
