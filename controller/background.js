// Chrome adds this extension moments after an app's first start, so load it into pages that are already open
chrome.runtime.onInstalled.addListener(async () => {
  for (const tab of await chrome.tabs.query({url: 'https://*/*'}))
    chrome.scripting.executeScript({target: {tabId: tab.id, allFrames: true}, files: ['navigate.js']}).catch(() => {});
});
