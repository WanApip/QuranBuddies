"use strict";
/* Translation Mode — render supplied text, never generate translations. */
const QB_TRANSLATION = { language: null, selected: null, renderId: 0 };
function qtText(en, ms) { return QB_TRANSLATION.language === 'ms' ? ms : en; }
function qtNode(tag, cls, text) { const n = document.createElement(tag); if (cls) n.className=cls; if (text !== undefined) n.textContent=text; return n; }
function qtNonempty(v) { return typeof v === 'string' && v.trim().length > 0; }
function qtSynthetic(v) { return v.synthetic === true || v.source === 'Synthetic frontend test' || String(v.verse_id).startsWith('ui-test-'); }

function qtAuthorizedTranslation(verse, language) {

    if (!["en", "ms"].includes(language)) {
        return false;
    }

    const text = verse[`translation_${language}`];

    const source =
        verse.translation_sources?.[language];

    if (
        !qtNonempty(text) ||
        !source ||
        !qtNonempty(source.source_id)
    ) {
        return false;
    }

    return (
        verse.verified === true &&
        verse.source_verified === true &&
        verse.content_review_status === "approved" &&
        verse.development !== true &&
        source.verified === true &&
        source.source_verified === true &&
        source.content_review_status === "approved"
    );

}

function qtRows(records, surah) {

    if (
        !Array.isArray(records) ||
        !surah ||
        !Number.isInteger(surah.number) ||
        surah.number < 78 ||
        surah.number > 114
    ) {
        return [];
    }

    const counts = new Map();

    for (const verse of records) {

        if (
            verse &&
            verse.surah_no === surah.number
        ) {

            counts.set(
                verse.ayah_no,
                (counts.get(verse.ayah_no) || 0) + 1
            );

        }

    }

    return records.filter(verse =>

        verse &&
        verse.surah_no === surah.number &&
        Number.isInteger(verse.ayah_no) &&
        verse.ayah_no >= 1 &&
        verse.ayah_no <= surah.ayahs &&
        counts.get(verse.ayah_no) === 1 &&
        verse.verse_id ===
            `${surah.number}:${verse.ayah_no}` &&
        verse.verified === true &&
        verse.source_verified === true &&
        verse.content_review_status === "approved" &&
        verse.development !== true &&
        verse.production_approved !== false &&
        !qtSynthetic(verse) &&
        qtNonempty(verse.arabic_text) &&
        qtNonempty(verse.source_id) &&
        verse.arabic_source?.source_id === verse.source_id

    ).map(verse => ({

        ...verse,

        translation_en:
            qtAuthorizedTranslation(verse, "en")
                ? verse.translation_en
                : null,

        translation_ms:
            qtAuthorizedTranslation(verse, "ms")
                ? verse.translation_ms
                : null

    })).sort(
        (a, b) => a.ayah_no - b.ayah_no
    );

}

function qtBuddy(surah, verse) {
    const context=document.getElementById('buddy-context'); const input=document.getElementById('message-input');
    context.hidden=false;
    context.textContent=verse ? (qtSynthetic(verse) ? `Context: UI test ${verse.ayah_no}` : `Context: ${surah.name} ${verse.verse_id}`) : `Context: ${surah.name} (${surah.number})`;
    input.placeholder=verse ? (qtSynthetic(verse)?qtText('Ask about this test row...','Tanya tentang baris ujian ini...'):qtText(`Ask about ayah ${verse.ayah_no}...`,`Tanya tentang ayat ${verse.ayah_no}...`)) : qtText('Ask about a word or ayah...','Tanya tentang perkataan atau ayat...');
}
function qtTranslation(v, lang) {
    const wrap=qtNode('div','qt-translation'); wrap.lang=lang;
    if (QB_TRANSLATION.language==='both') wrap.append(qtNode('span','qt-language-label',lang==='en'?'English':'Bahasa Melayu'));
    const text=v[`translation_${lang}`];
    wrap.append(qtNode('span','qt-copy',qtNonempty(text)?text:(lang==='en'?'Translation unavailable.':'Terjemahan tidak tersedia.')));
    return wrap;
}
function qtRenderRows(panel, rows, surah) {
    const list=panel.querySelector('.qt-list'); list.replaceChildren();
    const notice=panel.querySelector('.qt-notice');
    notice.hidden=false;
    if (!rows.length) notice.textContent=qtText('Reviewed Quranic verse data is not available yet.','Data ayat al-Quran yang disemak belum tersedia.');
    else if (rows.some(qtSynthetic)) notice.textContent='UI TEST ONLY — synthetic Arabic text and translations, not Quranic verses.';
    else if (rows.length!==surah.ayahs) notice.textContent=qtText(`Available verses: ${rows.length} of ${surah.ayahs}. Dataset incomplete.`,`Ayat tersedia: ${rows.length} daripada ${surah.ayahs}. Data belum lengkap.`);
    else notice.hidden=true;
    for (const v of rows) {
        const row=qtNode('button','qt-row'); row.type='button'; row.dataset.tooltip=qtText('Click to ask Buddy','Klik untuk tanya Buddy');
        const active=QB_TRANSLATION.selected===v.verse_id; row.classList.toggle('selected',active); row.setAttribute('aria-pressed',String(active));
        row.setAttribute('aria-label',qtSynthetic(v)?`Synthetic UI test row ${v.ayah_no}`:`Ayah ${v.verse_id}`);
        const number=qtNode('span','qt-number',qtSynthetic(v)?`T${v.ayah_no}`:String(v.ayah_no));
        const translations=qtNode('div','qt-translations');
        for (const lang of (QB_TRANSLATION.language==='both'?['en','ms']:[QB_TRANSLATION.language])) translations.append(qtTranslation(v,lang));
        const arabic=qtNode('span','qt-arabic',v.arabic_text); arabic.lang='ar'; arabic.dir='rtl';
        const source=qtNode('small','qt-source',qtSynthetic(v)?'Synthetic frontend test — not Quranic content.':`${qtText('Source','Sumber')}: ${v.source || v.source_id}`);
        row.append(number,translations,arabic,source);
        row.addEventListener('click',()=>{
            QB_TRANSLATION.selected=QB_TRANSLATION.selected===v.verse_id?null:v.verse_id;
            for (const item of list.querySelectorAll('.qt-row')) {item.classList.remove('selected');item.setAttribute('aria-pressed','false');}
            if (QB_TRANSLATION.selected) {row.classList.add('selected');row.setAttribute('aria-pressed','true');}
            qtBuddy(surah,QB_TRANSLATION.selected?v:null);

            if (
                QB_TRANSLATION.selected &&
                !qtSynthetic(v)
            ) {

                const input =
                    document.getElementById("message-input");

                if (
                    input &&
                    !input.disabled &&
                    !input.value.trim()
                ) {

                    input.value =
                        QB_TRANSLATION.language === "ms"
                            ? `Terjemahkan ${v.verse_id} ke Bahasa Melayu.`
                            : QB_TRANSLATION.language === "both"
                                ? `Read verse ${v.verse_id}.`
                                : `Translate ${v.verse_id} into English.`;

                    input.dispatchEvent(
                        new Event(
                            "input",
                            {bubbles: true}
                        )
                    );

                }

            }


        });
        row.addEventListener('keydown',event=>{if(event.key==='Escape' && QB_TRANSLATION.selected){event.preventDefault();QB_TRANSLATION.selected=null; for(const item of list.querySelectorAll('.qt-row')){item.classList.remove('selected');item.setAttribute('aria-pressed','false');} qtBuddy(surah,null);}});
        list.append(row);
    }
}
async function renderTranslationMode(surah) {
    const panel=document.querySelector('.content-panel'); if(!panel || !surah) return;
    const id=++QB_TRANSLATION.renderId; QB_TRANSLATION.selected=null;
    if(QB_TRANSLATION.language!=='both') QB_TRANSLATION.language=QB_READER.language==='ms'?'ms':'en';
    panel.classList.add('qt-panel'); panel.replaceChildren();
    const instruction=qtNode('p','qt-instruction'); const controls=qtNode('div','qt-controls'); controls.setAttribute('role','group'); controls.setAttribute('aria-label','Translation language');
    const notice=qtNode('p','qt-notice','Loading Quranic verses...'); notice.setAttribute('role','status'); const list=qtNode('div','qt-list'); panel.append(instruction,controls,notice,list);
    let rows=null; let failed=false;
    const update=()=>{
        instruction.textContent=qtText('Arabic and translation side by side. Select a row to ask Buddy.','Teks Arab dan terjemahan bersebelahan. Pilih baris untuk bertanya kepada Buddy.');
        for(const b of controls.children){const active=b.dataset.language===QB_TRANSLATION.language;b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active));}
        if(rows!==null) qtRenderRows(panel,rows,surah);
        if(failed) notice.textContent=qtText('Unable to load verse data. Please try again.','Data ayat tidak dapat dimuatkan. Sila cuba lagi.');
        qtBuddy(surah,rows?.find(v=>v.verse_id===QB_TRANSLATION.selected));
    };
    for(const [code,label] of [['en','English'],['ms','Bahasa Melayu'],['both','Both / Kedua-dua']]) {
        const b=qtNode('button','reader-language-btn',label);b.type='button';b.dataset.language=code;
        b.addEventListener('click',()=>{QB_TRANSLATION.language=code;if(code!=='both') QB_READER.language=code;update();});controls.append(b);
    }
    update();
    try {
        const data=await loadReaderVerses(surah.number);
        if(id!==QB_TRANSLATION.renderId || !panel.isConnected || !list.isConnected) return;
        rows=qtRows(data, surah); update();
    } catch(error) {
        if(id!==QB_TRANSLATION.renderId || !panel.isConnected || !list.isConnected) return;
        console.error('Translation mode:',error); failed=true; update();
    }
}
/* Select a Surah while preserving Translation mode. */
function renderTranslationDirectory() {
    mainContent.replaceChildren();
    const back=qtNode('button','back-btn','← Back to Home');back.type='button';back.dataset.view='home';
    const title=qtNode('h1','qt-directory-title','Choose a Surah to translate');const grid=qtNode('div','surah-grid');
    for(const surah of surahs){const b=createSurahCard(surah);delete b.dataset.surah;b.addEventListener('click',()=>openSurah(surah.number,'translation'));grid.append(b);}
    mainContent.append(back,title,grid);
}
console.log('Translation mode initialized.');
