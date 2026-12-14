const el = id => document.getElementById(id);
const defaults = {endpoint: '', tokens: 128, temperature: 0.7, seed: 42};
let config = {...defaults};
try {
  Object.assign(config, JSON.parse(localStorage.getItem('interview-settings')));
} catch { /* Storage is optional. */ }
// Older versions saved generation settings without enforcing the API bounds.
if (!Number.isInteger(config.tokens) || config.tokens < 1 || config.tokens > 512) config.tokens = defaults.tokens;
if (!Number.isFinite(config.temperature) || config.temperature < 0 || config.temperature > 1.5) config.temperature = defaults.temperature;

const api = path => (config.endpoint || '/api') + path;
let healthCheck = 0;
async function checkHealth() {
  const revision = ++healthCheck;
  let data;
  try {
    const response = await fetch(api('/health'), {signal: AbortSignal.timeout(6000)});
    if (response.ok) data = await response.json();
  } catch { /* Reflect an unreachable API in the status indicator. */ }
  if (revision !== healthCheck) return;
  const online = data?.status === 'ok';
  el('health').textContent = online ? 'API online' : 'API offline';
  el('health').classList.toggle('online', online);
  el('health').title = online ? [data.model, data.quantization].filter(Boolean).join(' · ') : 'Check the API address in Settings.';
}
el('configure').onclick = () => {
  for (const key of Object.keys(defaults)) el(key).value = config[key];
  el('settings').showModal();
};
el('dismiss').onclick = () => el('settings').close();
el('endpoint').oninput = () => el('endpoint').setCustomValidity('');
el('preferences').onsubmit = event => {
  event.preventDefault();
  const endpoint = el('endpoint').value.trim().replace(/\/+$/, '');
  if (endpoint && !/^https?:\/\//i.test(endpoint)) {
    el('endpoint').setCustomValidity('Enter an HTTP or HTTPS address.');
    el('endpoint').reportValidity();
    return;
  }
  config = {endpoint, tokens: el('tokens').valueAsNumber, temperature: el('temperature').valueAsNumber, seed: el('seed').valueAsNumber};
  try { localStorage.setItem('interview-settings', JSON.stringify(config)); } catch {}
  el('settings').close();
  checkHealth();
};
el('prompts').onclick = event => {
  const button = event.target.closest('button');
  if (!button) return;
  el('question').value = button.textContent;
  el('question').focus();
};
function showAnswer(question, answer, latency) {
  const card = document.createElement('article');
  for (const [tag, value] of [['h3', question], ['p', answer], ['small', 'Generation time · ' + (latency / 1000).toFixed(2) + ' s']]) {
    const item = document.createElement(tag);
    item.textContent = value;
    card.append(item);
  }
  el('answers').prepend(card);
}
el('composer').onsubmit = async event => {
  event.preventDefault();
  const question = el('question').value.trim();
  if (!question) {
    el('feedback').textContent = 'Enter a question first.';
    el('question').focus();
    return;
  }
  if (el('send').disabled) return;
  if (Array.from(question).length > 2000) {
    el('feedback').textContent = 'Shorten your question to 2,000 characters or fewer.';
    el('question').focus();
    return;
  }
  el('send').disabled = true;
  el('feedback').textContent = 'Generating an answer on CPU…';
  try {
    const response = await fetch(api('/chat'), {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({question, max_new_tokens: config.tokens, temperature: config.temperature, seed: config.seed}),
      signal: AbortSignal.timeout(300000)
    });
    if (response.status === 422) {
      const {detail} = await response.json();
      const issues = Array.isArray(detail) ? detail.map(item => [item.loc?.at(-1), item.msg].filter(Boolean).join(': ')).join('; ') : detail;
      throw new Error(issues || 'Check the question and generation settings.');
    }
    if (!response.ok) throw new Error('API returned ' + response.status + '. Check the backend and retry.');
    const {answer, latency_ms} = await response.json();
    if (typeof answer !== 'string' || !Number.isInteger(latency_ms)) throw new Error('Unexpected API response.');
    showAnswer(question, answer, latency_ms);
    if (el('question').value.trim() === question) el('question').value = '';
    el('feedback').textContent = 'Answer ready.';
  } catch (error) {
    el('feedback').textContent = error instanceof TypeError ? 'Could not reach the API. Check Settings and try again.' : error.message;
  } finally {
    el('send').disabled = false;
    checkHealth();
  }
};
checkHealth();
