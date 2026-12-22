const centreSelect = document.querySelector("#centre-select");
const searchInput = document.querySelector("#name-search");
const searchForm = document.querySelector("#filters-form");
const clearButton = document.querySelector("#clear-button");
const txtButton = document.querySelector("#txt-button");
const pdfButton = document.querySelector("#pdf-button");
const rowsContainer = document.querySelector("#student-rows");
const statusMessage = document.querySelector("#app-status");
const resultsSummary = document.querySelector("#results-summary");
const installButton = document.querySelector("#install-button");
const pwaStatus = document.querySelector("#pwa-status");
const loginCard = document.querySelector("#login-card");
const loginForm = document.querySelector("#login-form");
const loginButton = document.querySelector("#login-button");
const loginStatus = document.querySelector("#login-status");
const usernameInput = document.querySelector("#username-input");
const passwordInput = document.querySelector("#password-input");
const studentApp = document.querySelector("#student-app");
const signoutButton = document.querySelector("#signout-button");
const API_BASE_URL = ["localhost", "127.0.0.1"].includes(location.hostname)
  ? ""
  : "http://127.0.0.1:8765";

let visibleRecords = 0;
let pendingInstallPrompt = null;
let accessToken = null;
const passportObjectUrls = new Set();
const passportObserver = "IntersectionObserver" in window
  ? new IntersectionObserver((observations) => {
    for (const observation of observations) {
      if (observation.isIntersecting) {
        passportObserver.unobserve(observation.target);
        loadPassport(observation.target);
      }
    }
  }, { rootMargin: "120px" })
  : null;

async function requestApi(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }
  try {
    const response = await fetch(`${API_BASE_URL}${url}`, {
      ...options,
      headers,
      cache: "no-store",
    });
    if (response.status === 401 && url !== "/api/login") {
      returnToLogin("Your local session expired. Sign in again.");
    }
    return response;
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        "Cannot reach the local companion. Start VeriFormCompanion.exe on this PC and allow local-network access for the site if prompted.",
      );
    }
    throw error;
  }
}

async function requestJson(url, options) {
  const response = await requestApi(url, options);
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new Error(`The local app returned an unreadable response (${response.status}).`);
  }
  if (!response.ok) {
    throw new Error(payload.error || `Request failed (${response.status}).`);
  }
  return payload;
}

function showStatus(message, isError = false) {
  statusMessage.textContent = message;
  statusMessage.classList.toggle("error", isError);
}

function setExportEnabled(enabled) {
  txtButton.disabled = !enabled;
  pdfButton.disabled = !enabled;
}

function clearRecordView() {
  if (passportObserver) {
    for (const image of rowsContainer.querySelectorAll("img.passport")) {
      passportObserver.unobserve(image);
    }
  }
  for (const objectUrl of passportObjectUrls) {
    URL.revokeObjectURL(objectUrl);
  }
  passportObjectUrls.clear();
  rowsContainer.replaceChildren();
  visibleRecords = 0;
  setExportEnabled(false);
}

function returnToLogin(message) {
  accessToken = null;
  clearRecordView();
  studentApp.hidden = true;
  loginCard.hidden = false;
  signoutButton.hidden = true;
  passwordInput.value = "";
  loginStatus.textContent = message;
}

function showEmptyMessage(message) {
  rowsContainer.replaceChildren();
  const row = document.createElement("tr");
  row.className = "empty-row";
  const cell = document.createElement("td");
  cell.colSpan = 11;
  cell.textContent = message;
  row.append(cell);
  rowsContainer.append(row);
}

function appendCell(row, value) {
  const cell = document.createElement("td");
  cell.textContent = value === null || value === undefined ? "" : String(value);
  row.append(cell);
}

function makePassportCell(record) {
  const cell = document.createElement("td");
  if (!record.image_size) {
    const placeholder = document.createElement("span");
    placeholder.className = "passport-placeholder";
    placeholder.textContent = "No image";
    cell.append(placeholder);
    return cell;
  }

  const image = document.createElement("img");
  image.className = "passport";
  image.dataset.passportUrl = record.passport_url;
  image.alt = `Passport for ${record.name}`;
  image.loading = "lazy";
  image.onerror = () => {
    showStatus("A passport image could not be displayed.", true);
    const placeholder = document.createElement("span");
    placeholder.className = "passport-placeholder";
    placeholder.textContent = "Unavailable";
    image.replaceWith(placeholder);
  };
  cell.append(image);
  if (passportObserver) {
    passportObserver.observe(image);
  } else {
    loadPassport(image);
  }
  return cell;
}

async function loadPassport(image) {
  try {
    const response = await requestApi(image.dataset.passportUrl);
    if (!response.ok) {
      let payload;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      throw new Error(payload?.error || `Passport request failed (${response.status}).`);
    }
    const objectUrl = URL.createObjectURL(await response.blob());
    if (!image.isConnected) {
      URL.revokeObjectURL(objectUrl);
      return;
    }
    passportObjectUrls.add(objectUrl);
    image.src = objectUrl;
  } catch (error) {
    showStatus(error.message, true);
    const placeholder = document.createElement("span");
    placeholder.className = "passport-placeholder";
    placeholder.textContent = "Unavailable";
    image.replaceWith(placeholder);
  }
}

function formatImageSize(size) {
  if (!size) {
    return "0 B";
  }
  if (size < 1024) {
    return `${size} B`;
  }
  return `${(size / 1024).toFixed(1)} KB`;
}

function renderRecords(records) {
  clearRecordView();
  rowsContainer.replaceChildren();
  if (!records.length) {
    showEmptyMessage("No students match this CentreNo and name search.");
    return;
  }

  const fragment = document.createDocumentFragment();
  for (const record of records) {
    const row = document.createElement("tr");
    row.append(makePassportCell(record));
    appendCell(row, record.candidate_id);
    appendCell(row, record.cass_reference);
    appendCell(row, record.name);
    appendCell(row, record.date_of_birth);
    appendCell(row, record.sex);
    appendCell(row, record.nin);
    appendCell(row, record.disability);
    appendCell(row, record.use_braille ? "Yes" : "No");
    appendCell(row, record.phone);
    appendCell(row, formatImageSize(record.image_size));
    fragment.append(row);
  }
  rowsContainer.append(fragment);
}

async function loadCentres() {
  showStatus("Loading CentreNos from the local database…");
  try {
    const payload = await requestJson("/api/centres");
    centreSelect.replaceChildren();
    const prompt = document.createElement("option");
    prompt.value = "";
    prompt.textContent = "Choose a CentreNo";
    centreSelect.append(prompt);

    for (const centre of payload.centres) {
      const option = document.createElement("option");
      option.value = centre.code;
      option.textContent = centre.name
        ? `${centre.code} - ${centre.name}`
        : centre.code;
      centreSelect.append(option);
    }

    centreSelect.disabled = false;
    if (!payload.centres.length) {
      resultsSummary.textContent = "No CentreCodes were found in Entries.";
      showStatus("The database contains no CentreCodes.", true);
      return;
    }
    resultsSummary.textContent = "Select a CentreNo to begin.";
    showStatus("Connected to the local database.");
  } catch (error) {
    centreSelect.replaceChildren();
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "Could not load CentreNos";
    centreSelect.append(option);
    showStatus(error.message, true);
  }
}

async function loadEntries() {
  const centreCode = centreSelect.value;
  if (!centreCode) {
    visibleRecords = 0;
    setExportEnabled(false);
    resultsSummary.textContent = "Select a CentreNo to begin.";
    showEmptyMessage("Choose a CentreNo to load students.");
    return;
  }

  const query = new URLSearchParams({
    centre: centreCode,
    q: searchInput.value.trim(),
  });
  showStatus("Loading students…");
  setExportEnabled(false);
  showEmptyMessage("Loading students…");

  try {
    const payload = await requestJson(`/api/entries?${query}`);
    renderRecords(payload.records);
    visibleRecords = payload.records.length;
    const searchLabel = payload.search_name
      ? ` matching “${payload.search_name}”`
      : "";
    resultsSummary.textContent =
      `${visibleRecords} student${visibleRecords === 1 ? "" : "s"}${searchLabel}`;
    setExportEnabled(visibleRecords > 0);
    showStatus("Connected to the local database.");
  } catch (error) {
    visibleRecords = 0;
    setExportEnabled(false);
    showEmptyMessage("Could not load student entries.");
    resultsSummary.textContent = "Student list unavailable.";
    showStatus(error.message, true);
  }
}

async function downloadExport(format) {
  if (!centreSelect.value || !visibleRecords) {
    return;
  }
  const query = new URLSearchParams({
    centre: centreSelect.value,
    q: searchInput.value.trim(),
  });
  showStatus(`Preparing ${format.toUpperCase()} export…`);
  try {
    const response = await requestApi(`/api/export/${format}?${query}`);
    if (!response.ok) {
      let payload;
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
      throw new Error(payload?.error || `Export failed (${response.status}).`);
    }

    const disposition = response.headers.get("Content-Disposition") || "";
    const filename = disposition.match(/filename="([^"]+)"/)?.[1]
      || `Students.${format}`;
    const objectUrl = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename;
    link.hidden = true;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    showStatus(`${format.toUpperCase()} export downloaded.`);
  } catch (error) {
    showStatus(error.message, true);
  }
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  loginButton.disabled = true;
  loginStatus.textContent = "Signing in…";
  try {
    const payload = await requestJson("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: usernameInput.value.trim(),
        password: passwordInput.value,
      }),
    });
    accessToken = payload.access_token;
    passwordInput.value = "";
    loginCard.hidden = true;
    studentApp.hidden = false;
    signoutButton.hidden = false;
    await loadCentres();
  } catch (error) {
    passwordInput.value = "";
    loginStatus.textContent = error.message;
  } finally {
    loginButton.disabled = false;
  }
});

signoutButton.addEventListener("click", async () => {
  let message = "Signed out.";
  try {
    await requestJson("/api/logout", { method: "POST" });
  } catch (error) {
    message = `Local sign-out could not be confirmed: ${error.message}`;
  }
  returnToLogin(message);
});

searchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  loadEntries();
});

centreSelect.addEventListener("change", loadEntries);

clearButton.addEventListener("click", () => {
  searchInput.value = "";
  loadEntries();
});

txtButton.addEventListener("click", () => downloadExport("txt"));
pdfButton.addEventListener("click", () => downloadExport("pdf"));

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  pendingInstallPrompt = event;
  installButton.hidden = false;
});

installButton.addEventListener("click", async () => {
  if (!pendingInstallPrompt) {
    return;
  }
  pendingInstallPrompt.prompt();
  await pendingInstallPrompt.userChoice;
  pendingInstallPrompt = null;
  installButton.hidden = true;
});

if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("/service-worker.js")
    .then(() => {
      pwaStatus.textContent = "App shell ready. Keep the local companion running to access records.";
    })
    .catch(() => {
      pwaStatus.textContent = "PWA install support could not be enabled; browser access is still available.";
    });
} else {
  pwaStatus.textContent = "PWA installation is not supported in this browser context.";
}
