/* Ask ProcureHub (AI-B) chat panel. Owner: M1. Uses phApi from api.js. */
(function () {
  'use strict';
  const form = document.getElementById('ph-ask-form');
  if (!form) return;
  const input = document.getElementById('ph-question');
  const docType = document.getElementById('ph-doctype');
  const chat = document.getElementById('ph-chat');
  const empty = document.getElementById('ph-empty');
  const button = document.getElementById('ph-ask-btn');
  const spinner = document.getElementById('ph-spinner');
  const errorBox = document.getElementById('ph-error');
  const esc = phApi.escapeHtml;

  function busy(on) {
    button.disabled = on;
    input.disabled = on;
    spinner.classList.toggle('d-none', !on);
  }

  function addQuestion(text) {
    if (empty) empty.remove();
    const div = document.createElement('div');
    div.className = 'ph-q';
    div.textContent = text;
    chat.appendChild(div);
  }

  function sourcesHtml(sources) {
    if (!sources || !sources.length) return '';
    return '<div class="mt-2 small"><div class="text-secondary mb-1">Sources</div>' +
      sources.map((s) => '<div class="ph-source mb-1"><strong>' + esc(s.document) + '</strong> · ' +
        esc(s.section) + ' · v' + esc(s.version) +
        ' <span class="text-secondary">(score ' + esc(s.score) + ')</span></div>').join('') + '</div>';
  }

  function addAnswer(data) {
    const div = document.createElement('div');
    div.className = 'ph-a';
    const fallback = data.meta && data.meta.fallback
      ? '<div class="alert alert-warning py-1 px-2 small mb-2"><i class="bi bi-exclamation-triangle"></i> The AI model is unavailable, so these are passages from the approved documents.</div>' : '';
    const followUp = data.followUpRequired
      ? '<button type="button" class="btn btn-sm btn-outline-primary mt-2 ph-follow">Send to my account manager</button>' : '';
    div.innerHTML = fallback +
      '<div class="d-flex justify-content-between align-items-start gap-2">' +
      '<div class="ph-answer">' + esc(data.answer) + '</div>' +
      '<span class="badge badge-conf-' + esc(data.confidence) + '" title="Confidence">' + esc(data.confidence) + '</span></div>' +
      sourcesHtml(data.sources) + followUp +
      '<div class="small text-secondary mt-1">' + esc(data.meta.retrieval) + ' retrieval · ' +
      esc(Math.round(data.meta.latencyMs / 100) / 10) + ' s</div>';
    const btn = div.querySelector('.ph-follow');
    if (btn) {
      btn.addEventListener('click', async () => {
        btn.disabled = true;
        try {
          const res = await phApi.post('/api/ai/knowledge/follow-up/', { interactionId: data.interactionId });
          btn.outerHTML = '<div class="small text-success mt-2"><i class="bi bi-check2"></i> ' + esc(res.message) + '</div>';
        } catch (err) {
          btn.disabled = false;
          btn.textContent = err.message;
        }
      });
    }
    chat.appendChild(div);
    chat.scrollTop = chat.scrollHeight;
  }

  async function ask(question) {
    errorBox.textContent = '';
    addQuestion(question);
    busy(true);
    try {
      const data = await phApi.post('/api/ai/knowledge/ask/', {
        question: question,
        filters: { docType: docType.value || null },
      });
      addAnswer(data);
    } catch (err) {
      errorBox.textContent = (err.fields && err.fields.question) || err.message;
    } finally {
      busy(false);
      input.value = '';
      input.focus();
    }
  }

  form.addEventListener('submit', (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (question) ask(question);
  });
  document.querySelectorAll('.ph-example').forEach((btn) => {
    btn.addEventListener('click', () => ask(btn.textContent.trim()));
  });
})();
