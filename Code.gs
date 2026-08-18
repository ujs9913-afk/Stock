const TELEGRAM_BOT_TOKEN = 'YOUR_BOT_TOKEN';
const TELEGRAM_CHAT_ID = 'YOUR_CHAT_ID';

function sendTelegramMessage(message) {
  if (!TELEGRAM_BOT_TOKEN || !TELEGRAM_CHAT_ID) {
    Logger.log('Telegram settings are missing.');
    return;
  }

  const url = 'https://api.telegram.org/bot' + TELEGRAM_BOT_TOKEN + '/sendMessage';
  const payload = {
    method: 'post',
    contentType: 'application/json',
    payload: JSON.stringify({
      chat_id: TELEGRAM_CHAT_ID,
      text: message,
      parse_mode: 'HTML'
    })
  };

  try {
    const response = UrlFetchApp.fetch(url, payload);
    Logger.log(response.getContentText());
  } catch (error) {
    Logger.log('Telegram Send Error: ' + error.toString());
  }
}

function getLatestTradeInfo(sheet) {
  const lastRow = sheet.getLastRow();
  if (lastRow < 2) {
    return null;
  }

  const headers = sheet.getRange(1, 1, 1, sheet.getLastColumn()).getValues()[0];
  const values = sheet.getRange(lastRow, 1, 1, headers.length).getValues()[0];

  const rowData = {};
  headers.forEach((header, index) => {
    rowData[header] = values[index];
  });

  return rowData;
}

function onEdit(e) {
  const sheet = e && e.range ? e.range.getSheet() : null;
  if (!sheet) {
    return;
  }

  const editedRow = e.range.getRow();
  if (editedRow < 2) {
    return;
  }

  const rowData = getLatestTradeInfo(sheet);
  if (!rowData) {
    return;
  }

  const ticker = rowData['티커(Ticker)'] || rowData['티커'] || '';
  const stockName = rowData['종목명'] || '';
  const category = rowData['구분(매수/매도)'] || rowData['구분'] || '';
  const unitPrice = rowData['매매단가'] || 0;
  const quantity = rowData['수량'] || 0;
  const totalAmount = Number(unitPrice) * Number(quantity);

  if (!stockName || !ticker || !category) {
    return;
  }

  const message =
    '📢 [주식 매매 기록 알림]\n' +
    '- 종목: ' + stockName + '(' + ticker + ')\n' +
    '- 구분: ' + category + '\n' +
    '- 단가: ' + Number(unitPrice).toLocaleString() + '\n' +
    '- 수량: ' + Number(quantity).toLocaleString() + '\n' +
    '- 총액: ' + Number(totalAmount).toLocaleString();

  sendTelegramMessage(message);
}

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('주식 알림')
    .addItem('수동 알림 테스트', 'manualTelegramTest')
    .addToUi();
}

function manualTelegramTest() {
  const sheet = SpreadsheetApp.getActiveSheet();
  const rowData = getLatestTradeInfo(sheet);
  if (!rowData) {
    SpreadsheetApp.getUi().alert('데이터가 없습니다.');
    return;
  }

  const ticker = rowData['티커(Ticker)'] || rowData['티커'] || '';
  const stockName = rowData['종목명'] || '';
  const category = rowData['구분(매수/매도)'] || rowData['구분'] || '';
  const unitPrice = rowData['매매단가'] || 0;
  const quantity = rowData['수량'] || 0;
  const totalAmount = Number(unitPrice) * Number(quantity);

  const message =
    '📢 [주식 매매 기록 알림]\n' +
    '- 종목: ' + stockName + '(' + ticker + ')\n' +
    '- 구분: ' + category + '\n' +
    '- 단가: ' + Number(unitPrice).toLocaleString() + '\n' +
    '- 수량: ' + Number(quantity).toLocaleString() + '\n' +
    '- 총액: ' + Number(totalAmount).toLocaleString();

  sendTelegramMessage(message);
}
