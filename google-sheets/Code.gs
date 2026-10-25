/**
 * Пользовательская функция для Google Таблиц: запрос к Heli.
 * Ключ HELI_API_KEY храните только в свойствах скрипта, не в коде и не в ячейках.
 * Base URL: https://getheli.ru/v1
 *
 * @param {string} prompt Текст запроса к модели.
 * @param {string} [model] Необязательный слаг модели (по умолчанию deepseek/deepseek-v4-flash).
 * @return {string} Текст ответа ассистента или сообщение об ошибке.
 * @customfunction
 */
function ASK(prompt, model) {
  if (prompt === null || prompt === undefined || String(prompt).trim() === '') {
    return 'Укажите текст запроса: =ASK("ваш вопрос")';
  }

  var apiKey = PropertiesService.getScriptProperties().getProperty('HELI_API_KEY');
  if (!apiKey || String(apiKey).trim() === '') {
    return 'Не задан HELI_API_KEY. Проект → Настройки проекта → Свойства скрипта. Запрос к API не отправлялся.';
  }

  var modelName =
    model !== null && model !== undefined && String(model).trim() !== ''
      ? String(model).trim()
      : 'deepseek/deepseek-v4-flash';

  var options = {
    method: 'post',
    contentType: 'application/json',
    headers: {
      Authorization: 'Bearer ' + String(apiKey).trim(),
    },
    payload: JSON.stringify({
      model: modelName,
      messages: [{ role: 'user', content: String(prompt) }],
    }),
    muteHttpExceptions: true,
  };

  var response = UrlFetchApp.fetch('https://getheli.ru/v1/chat/completions', options);
  var status = response.getResponseCode();
  var body = response.getContentText();

  if (status === 401) {
    return '401: неверный или отозванный ключ. Проверьте HELI_API_KEY в свойствах скрипта.';
  }
  if (status === 402) {
    return '402: баланс Heli равен нулю — пополните его в кабинете getheli.ru';
  }
  if (status === 429) {
    return '429: слишком много неуспешных попыток авторизации с одного IP. Подождите и запустите снова.';
  }
  if (status !== 200) {
    return 'Heli HTTP ' + status;
  }

  var data;
  try {
    data = JSON.parse(body);
  } catch (parseErr) {
    return 'Ответ API не JSON (HTTP ' + status + ').';
  }

  if (
    data &&
    data.choices &&
    data.choices.length > 0 &&
    data.choices[0].message &&
    data.choices[0].message.content != null
  ) {
    return data.choices[0].message.content;
  }

  return 'Ответ API без текста в choices[0].message.content';
}
