// Chrome adds this extension moments after an app's first start, so load it into pages that are already open
chrome.runtime.onInstalled.addListener(async () => {
  for (const tab of await chrome.tabs.query({url: ['https://*/*', 'http://127.0.0.1:4533/*', 'http://127.0.0.1:8097/*']}))
    chrome.scripting.executeScript({target: {tabId: tab.id, allFrames: true}, files: ['navigate.js']}).catch(() => {});
});
