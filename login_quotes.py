"""Display one sourced quote per visit, keeping it steady during sign-in retries."""
from html import escape
import json
from pathlib import Path
from secrets import randbelow, token_hex

import streamlit as st


QUOTES = json.loads((Path(__file__).parent / 'assets/login-quotes.json').read_text(encoding='utf8'))


def show_welcome_quote():
    if 'broker_quote_visit' not in st.session_state:
        st.session_state.broker_quote_visit = token_hex(12)
        st.session_state.broker_quote_fallback = randbelow(len(QUOTES))
    visit = st.session_state.broker_quote_visit
    fallback = st.session_state.broker_quote_fallback
    quote = QUOTES[fallback]
    data = json.dumps(QUOTES).replace('<', '\\u003c')
    quote_content = f'''
  <blockquote><p>{escape(quote['text'])}</p></blockquote>
  <a href="{escape(quote['source'])}" target="_blank" rel="noopener noreferrer">{escape(quote['author'])}</a>'''
    st.html(f'''
<aside class="broker-login-quote" id="broker-quote-{visit}">{quote_content}</aside>
<dialog class="broker-welcome-dialog" id="broker-welcome-{visit}" aria-labelledby="broker-welcome-title-{visit}">
  <h2 id="broker-welcome-title-{visit}">Welcome, Hamza.</h2>
  <p class="broker-welcome-greeting">Good luck today. One good conversation can open a door.</p>
  <div class="broker-welcome-quote">{quote_content}</div>
  <button type="button" class="broker-welcome-continue">Continue to sign in</button>
</dialog>
<script>
(() => {{
    const visit = "{visit}";
    const quotes = {data};
    const card = document.getElementById('broker-quote-' + visit);
    const welcome = document.getElementById('broker-welcome-' + visit);
    let index = {fallback};
    try {{
        const tabKey = 'station-leads-quote-visit';
        const deckKey = 'station-leads-quote-position';
        const current = JSON.parse(sessionStorage.getItem(tabKey) || 'null');
        if (current?.visit === visit && Number.isInteger(current.index) && quotes[current.index]) {{
            index = current.index;
        }} else {{
            const saved = localStorage.getItem(deckKey);
            const next = Number(saved);
            if (saved !== null && Number.isInteger(next) && next >= 0) index = next % quotes.length;
            localStorage.setItem(deckKey, String((index + 1) % quotes.length));
            sessionStorage.setItem(tabKey, JSON.stringify({{visit, index}}));
        }}
    }} catch {{ /* Some browsers block local storage. Keep the server's visit quote. */ }}
    for (const quoteCard of [card, welcome?.querySelector('.broker-welcome-quote')]) {{
        if (!quoteCard) continue;
        quoteCard.querySelector('p').textContent = quotes[index].text;
        const source = quoteCard.querySelector('a');
        source.textContent = quotes[index].author;
        source.href = quotes[index].source;
    }}
    if (welcome && !welcome.open && document.documentElement.dataset.brokerWelcomeDismissed !== visit) {{
        const continueButton = welcome.querySelector('button');
        continueButton.addEventListener('click', () => welcome.close());
        welcome.addEventListener('close', () => {{
            document.documentElement.dataset.brokerWelcomeDismissed = visit;
            document.querySelector('input[type="password"]')?.focus();
        }}, {{once:true}});
        if (typeof welcome.showModal === 'function') {{
            welcome.showModal();
            continueButton.focus();
        }}
    }}
}})();
</script>''', unsafe_allow_javascript=True)
