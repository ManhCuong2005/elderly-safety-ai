'use strict';

const accountForm = element('account-form');
const confirmationForm = element('account-confirmation');
const passwordInput = element('account-password');
const codeInput = element('account-code');
const resendButton = element('confirmation-resend');
const confirmButton = element('confirmation-submit');
const confirmationBack = element('confirmation-back');
const workspace = element('workspace');
const screens = document.querySelectorAll('[data-screen]');
const sidebar = element('sidebar');
const sidebarToggle = element('sidebar-toggle');
const sidebarScrim = element('sidebar-scrim');
const sidebarAccount = element('sidebar-account');
const accountToggle = element('open-account');
const compactNavigation = window.matchMedia('(max-width: 840px)');
let registering = false;
let confirmationEmail = '';
let confirmationBusy = false;
let resendAfter = 0;
let resendTimer;
let telegramStep = '';
let currentRoute;
let historyMotion;
let poseMotion;

if (window.gsap && window.ScrollTrigger) gsap.registerPlugin(ScrollTrigger);

function accountMessage(id, text, error = false) {
  const item = element(id);
  item.textContent = text;
  item.hidden = !text;
  item.dataset.tone = error ? 'alert' : '';
}

function accountsMode(signup) {
  registering = signup;
  const label = signup ? 'Đăng ký' : 'Đăng nhập';
  element('account-heading').textContent = label;
  element('account-submit').textContent = label;
  element('account-switch').textContent = signup ? 'Về đăng nhập' : 'Tạo tài khoản';
  element('account-name-field').hidden = !signup;
  passwordInput.autocomplete = signup ? 'new-password' : 'current-password';
  passwordInput.minLength = signup ? 8 : 1;
  passwordInput.value = '';
  accountForm.querySelector('[data-show-password]').checked = false;
  passwordInput.type = 'password';
}

function showIdentity(user) {
  const name = (user.name || '').trim();
  element('profile-name').value = name;
  element('me-name').textContent = name || 'Chưa đặt tên';
  element('profile-email').textContent = element('me-email').textContent = user.email;
  element('sidebar-name').textContent = name || user.email;
  const initial = Array.from(name || user.email.trim())[0]?.toLocaleUpperCase('vi-VN') || '';
  for (const label of document.querySelectorAll('[data-avatar-initial]')) label.textContent = initial;
}

function showMonitor(user) {
  clearTimeout(resendTimer);
  confirmationForm.hidden = true;
  showIdentity(user);
  loadAccountAvatar();
  element('account-screen').hidden = true;
  workspace.hidden = false;
  element('skip-link').href = '#main-content';
  renderRoute();
  init().then(renderRoute);
}

function renderRoute() {
  if (workspace.hidden) return;
  let route = location.hash.slice(1);
  if (route === 'main-content' && currentRoute) {
    history.replaceState(null, '', `#${currentRoute}`);
    return;
  }
  if (!['camera', 'thu-video', 'toi', 'tai-khoan', 'cai-dat-camera', 'lich-su'].includes(route)) route = 'camera';
  // Chế độ thử video chỉ khả dụng khi truy cập tại máy chạy ứng dụng.
  if (route === 'thu-video' && status?.local === false) {
    route = 'camera';
    history.replaceState(null, '', '#camera');
  }
  if (route === currentRoute) return;
  const first = currentRoute === undefined;
  // Hủy tải dữ liệu và dọn hiệu ứng khi rời trang lịch sử.
  if (currentRoute === 'lich-su') {
    historyRequest?.abort();
    historyMotion?.revert();
  }
  currentRoute = route;
  // Camera và thử video dùng chung màn hình theo dõi.
  const screen = route === 'camera' || route === 'thu-video' ? 'monitor' : route;
  for (const view of screens) view.hidden = view.dataset.screen !== screen;
  poseMotion?.revert();
  if (screen === 'monitor') {
    selectMode(route === 'thu-video' ? 'upload' : 'camera');
    if (window.gsap && window.ScrollTrigger) {
      poseMotion = gsap.matchMedia();
      poseMotion.add('(prefers-reduced-motion: no-preference)', () => {
        gsap.from(poseButtons, {y: 5, duration: .23, stagger: .035, ease: 'power2.out',
          clearProps: 'transform', scrollTrigger: {trigger: '#postures', start: 'top 98%', once: true}});
        ScrollTrigger.refresh();
      });
    }
  }
  for (const link of document.querySelectorAll('[data-route]')) {
    if (link.dataset.route === route) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  element('workspace-title').textContent = route === 'toi' ? 'Tôi' :
    sidebar.querySelector('.mode [aria-current="page"]')?.textContent.trim() || 'Camera';
  accountToggle.classList.toggle('selected', route === 'toi');
  sidebarAccount.open = false;
  setSidebar(false);
  if (!first) {
    window.scrollTo(0, 0);
    document.querySelector(`[data-screen="${screen}"] h1`).focus({preventScroll: true});
  }
  if (route === 'tai-khoan') loadTelegram();
  if (route === 'cai-dat-camera') loadCameraSettings();
  if (route === 'lich-su') loadHistory();
}

window.addEventListener('hashchange', renderRoute);

function setSidebar(open, restoreFocus = false) {
  const expanded = open && compactNavigation.matches;
  sidebar.classList.toggle('is-open', expanded);
  sidebarScrim.hidden = !expanded;
  sidebarToggle.setAttribute('aria-expanded', String(expanded));
  sidebarToggle.setAttribute('aria-label', expanded ? 'Đóng điều hướng' : 'Mở điều hướng');
  element('main-content').inert = expanded;
  if (expanded) (sidebar.querySelector('.mode [aria-current="page"]') || sidebar.querySelector('.mode a')).focus();
  else if (restoreFocus) sidebarToggle.focus();
}

sidebarToggle.addEventListener('click', () => setSidebar(!sidebar.classList.contains('is-open')));
sidebarScrim.addEventListener('click', () => setSidebar(false, true));
compactNavigation.addEventListener('change', () => setSidebar(false));
sidebar.addEventListener('click', event => {
  const link = event.target.closest('a');
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  sidebarAccount.open = false;
  if (sidebar.classList.contains('is-open')) setSidebar(false, link.hash === location.hash);
});
document.addEventListener('click', event => {
  if (!sidebarAccount.contains(event.target)) sidebarAccount.open = false;
});
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape') return;
  if (sidebarAccount.open) {
    sidebarAccount.open = false;
    accountToggle.focus();
  } else if (sidebar.classList.contains('is-open')) setSidebar(false, true);
});

function showSignIn(configured) {
  confirmationForm.hidden = true;
  accountForm.hidden = !configured;
  accountMessage('account-message', configured ? '' : 'Máy chủ chưa cấu hình Supabase. Kiểm tra cấu hình rồi tải lại trang.');
  const hash = new URLSearchParams(location.hash.slice(1));
  if (hash.has('access_token') || hash.has('error_code')) {
    history.replaceState(null, '', location.pathname + location.search);
    if (configured) accountMessage('account-message', hash.has('error_code')
      ? 'Liên kết xác nhận không hợp lệ hoặc đã hết hạn.' : 'Email đã được xác nhận. Bạn có thể đăng nhập.');
  }
}

element('account-switch').addEventListener('click', () => {
  accountsMode(!registering);
  accountMessage('account-message', '');
  element(registering ? 'account-name' : 'account-email').focus();
});

function postAccount(action, body) {
  return api(`/api/account/${action}`, {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
  });
}

function updateResendButton() {
  clearTimeout(resendTimer);
  // Tính lại thời gian chờ theo đồng hồ để tránh đếm sai khi tab chạy nền.
  const seconds = Math.max(0, Math.ceil((resendAfter - Date.now()) / 1000));
  resendButton.disabled = confirmationBusy || seconds > 0;
  resendButton.textContent = seconds ? `Gửi lại sau ${seconds} giây` : 'Gửi lại mã';
  if (seconds && !confirmationForm.hidden) resendTimer = setTimeout(updateResendButton, 1000);
}

function showConfirmation(email, waitSeconds = 0) {
  if (confirmationEmail !== email) resendAfter = 0;
  if (waitSeconds) resendAfter = Date.now() + waitSeconds * 1000;
  confirmationEmail = email;
  element('confirmation-email').textContent = email;
  codeInput.value = '';
  accountForm.hidden = true;
  confirmationForm.hidden = false;
  accountMessage('account-message', '');
  updateResendButton();
  codeInput.focus();
}

function setConfirmationBusy(busy) {
  confirmationBusy = busy;
  confirmButton.disabled = confirmationBack.disabled = busy;
  updateResendButton();
}

accountForm.addEventListener('submit', async event => {
  event.preventDefault();
  const submit = element('account-submit');
  const toggle = element('account-switch');
  const email = element('account-email').value.trim();
  submit.disabled = toggle.disabled = true;
  accountMessage('account-message', 'Đang xử lý…');
  try {
    const data = await postAccount(registering ? 'register' : 'login', {
      email, password: passwordInput.value, name: element('account-name').value,
    });
    passwordInput.value = '';
    // Chuyển sang bước nhập mã nếu tài khoản cần xác nhận email.
    if (data.confirmation_required) showConfirmation(email, 60);
    else showMonitor(data.user);
  } catch (error) {
    if (error.code === 'email_not_confirmed') {
      passwordInput.value = '';
      showConfirmation(email);
    } else {
      if (registering && error.retryAfter > 0) {
        passwordInput.value = '';
        showConfirmation(email, error.retryAfter);
      }
      accountMessage('account-message', error.message, true);
    }
  } finally {
    submit.disabled = toggle.disabled = false;
  }
});

confirmationForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (confirmationBusy) return;
  setConfirmationBusy(true);
  accountMessage('account-message', 'Đang xác nhận mã…');
  try {
    const data = await postAccount('verify-email', {email: confirmationEmail, token: codeInput.value});
    codeInput.value = '';
    showMonitor(data.user);
  } catch (error) {
    accountMessage('account-message', error.message, true);
    codeInput.focus();
    codeInput.select();
  } finally {
    setConfirmationBusy(false);
  }
});

resendButton.addEventListener('click', async () => {
  if (confirmationBusy || Date.now() < resendAfter) return;
  setConfirmationBusy(true);
  accountMessage('account-message', 'Đang yêu cầu mã mới…');
  try {
    await postAccount('resend-email', {email: confirmationEmail});
    resendAfter = Date.now() + 60_000;
    codeInput.value = '';
    accountMessage('account-message', 'Đã yêu cầu gửi lại. Mở thư mới nhất, kể cả khi Gmail gộp nhiều thư cùng tiêu đề.');
    codeInput.focus();
  } catch (error) {
    if (error.retryAfter > 0) resendAfter = Date.now() + error.retryAfter * 1000;
    accountMessage('account-message', error.message, true);
  } finally {
    setConfirmationBusy(false);
  }
});

confirmationBack.addEventListener('click', () => {
  codeInput.value = '';
  accountsMode(false);
  showSignIn(true);
  updateResendButton();
  passwordInput.focus();
});

window.addEventListener('account-expired', () => {
  if (!workspace.hidden) {
    stopCamera();
    location.reload();
  }
});

const logoutButton = element('logout');
logoutButton.addEventListener('click', async () => {
  logoutButton.disabled = true;
  accountMessage('logout-message', '');
  try {
    await api('/api/account/logout', {method: 'POST'});
    stopCamera();
    location.reload();
  } catch (error) {
    accountMessage('logout-message', error.message, true);
    logoutButton.disabled = false;
  }
});

const avatarForm = element('avatar-form');
const avatarFile = element('avatar-file');
const avatarSave = element('avatar-save');
const avatarRemove = element('avatar-remove');
const avatarFilename = element('avatar-filename');
const avatarPreview = element('profile-avatar-image');
const avatarImages = document.querySelectorAll('[data-avatar-image]');
let avatarUrl;
let avatarPreviewUrl;
let avatarRevision = 0;

function showAvatarImage(image, url) {
  if (url) image.src = url;
  else image.removeAttribute('src');
  image.hidden = !url;
  image.previousElementSibling.hidden = Boolean(url);
}

function showSavedAvatar(blob) {
  // Giải phóng đường dẫn tạm của ảnh cũ trước khi hiển thị ảnh mới.
  if (avatarUrl) URL.revokeObjectURL(avatarUrl);
  avatarUrl = blob ? URL.createObjectURL(blob) : undefined;
  for (const image of avatarImages) {
    showAvatarImage(image, image === avatarPreview && avatarPreviewUrl ? avatarPreviewUrl : avatarUrl);
  }
  avatarRemove.hidden = !avatarUrl;
}

async function loadAccountAvatar() {
  const revision = avatarRevision;
  try {
    const photo = await api('/api/account/avatar');
    // Bỏ qua phản hồi cũ nếu ảnh đại diện đã thay đổi trong lúc tải.
    if (revision === avatarRevision) showSavedAvatar(photo);
  } catch (error) {
    if (revision === avatarRevision) accountMessage('avatar-status', error.message, true);
  }
}

function clearAvatarPreview() {
  if (avatarPreviewUrl) URL.revokeObjectURL(avatarPreviewUrl);
  avatarPreviewUrl = undefined;
  showAvatarImage(avatarPreview, avatarUrl);
}

avatarFile.addEventListener('change', () => {
  clearAvatarPreview();
  const file = avatarFile.files[0];
  avatarSave.disabled = true;
  avatarFilename.textContent = 'Chưa chọn ảnh';
  accountMessage('avatar-status', '');
  if (!file) return;
  if (!file.size || file.size > 5 * 1024 ** 2) {
    accountMessage('avatar-status', 'Chọn ảnh có dung lượng tối đa 5 MB.', true);
    avatarFile.value = '';
    return;
  }
  avatarPreviewUrl = URL.createObjectURL(file);
  avatarFilename.textContent = file.name;
  showAvatarImage(avatarPreview, avatarPreviewUrl);
  avatarSave.disabled = false;
});

async function saveAvatar(method, file) {
  avatarRevision += 1;
  avatarFile.disabled = avatarSave.disabled = avatarRemove.disabled = true;
  accountMessage('avatar-status', 'Đang cập nhật ảnh…');
  try {
    const photo = await api('/api/account/avatar', {method, body: file});
    avatarFile.value = '';
    avatarFilename.textContent = 'Chưa chọn ảnh';
    clearAvatarPreview();
    showSavedAvatar(photo);
    accountMessage('avatar-status', photo ? 'Đã lưu ảnh đại diện.' : 'Đã gỡ ảnh đại diện.');
  } catch (error) {
    accountMessage('avatar-status', error.message, true);
  } finally {
    avatarFile.disabled = avatarRemove.disabled = false;
    avatarSave.disabled = !avatarFile.files.length;
  }
}

avatarForm.addEventListener('submit', event => {
  event.preventDefault();
  const file = avatarFile.files[0];
  if (file && !avatarSave.disabled) saveAvatar('POST', file);
});
avatarRemove.addEventListener('click', () => saveAvatar('DELETE'));

element('profile-form').addEventListener('submit', async event => {
  event.preventDefault();
  const submit = event.submitter;
  submit.disabled = true;
  accountMessage('profile-status', 'Đang lưu tên…');
  try {
    const {user} = await postAccount('profile', {name: element('profile-name').value});
    showIdentity(user);
    accountMessage('profile-status', 'Đã lưu tên hiển thị.');
  } catch (error) {
    accountMessage('profile-status', error.message, true);
  } finally {
    submit.disabled = false;
  }
});

for (const toggle of document.querySelectorAll('[data-show-password]')) {
  toggle.addEventListener('change', () => {
    for (const input of toggle.form.querySelectorAll('input[autocomplete$="-password"]')) {
      input.type = toggle.checked ? 'text' : 'password';
    }
  });
}

const passwordForm = element('password-form');
const confirmed = element('confirm-password');
passwordForm.addEventListener('submit', async event => {
  event.preventDefault();
  const newPassword = element('new-password').value;
  if (newPassword !== confirmed.value) {
    accountMessage('password-status', 'Mật khẩu nhập lại chưa khớp.', true);
    confirmed.focus();
    return;
  }
  const submit = event.submitter;
  submit.disabled = true;
  accountMessage('password-status', 'Đang đổi mật khẩu…');
  try {
    await postAccount('password', {current_password: element('current-password').value, new_password: newPassword});
    passwordForm.reset();
    passwordForm.querySelector('[data-show-password]').dispatchEvent(new Event('change'));
    accountMessage('password-status', 'Đã đổi mật khẩu. Dùng mật khẩu mới cho lần đăng nhập sau.');
  } catch (error) {
    accountMessage('password-status', error.message, true);
  } finally {
    submit.disabled = false;
  }
});

const cameraSettingsFields = element('camera-settings-fields');
const absenceEnabled = element('absence-enabled');
const absenceSeconds = element('absence-seconds');
const absencePresets = cameraSettingsFields.querySelectorAll('[data-absence-seconds]');
let cameraSettingsBusy = false;

function updateAbsencePresets() {
  for (const preset of absencePresets) {
    preset.setAttribute('aria-pressed', String(Number(preset.dataset.absenceSeconds) === absenceSeconds.valueAsNumber));
  }
}

async function loadCameraSettings() {
  if (cameraSettingsBusy) return;
  // Khóa biểu mẫu cho đến khi đọc được cài đặt camera của tài khoản.
  cameraSettingsBusy = cameraSettingsFields.disabled = true;
  accountMessage('camera-settings-status', 'Đang tải cài đặt…');
  try {
    const settings = await api('/api/account/camera-settings');
    absenceEnabled.checked = settings.enabled;
    absenceSeconds.value = settings.seconds;
    updateAbsencePresets();
    cameraSettingsFields.disabled = false;
    accountMessage('camera-settings-status', '');
  } catch (error) {
    accountMessage('camera-settings-status', error.message);
  } finally {
    cameraSettingsBusy = false;
  }
}

absenceSeconds.addEventListener('input', updateAbsencePresets);
for (const preset of absencePresets) {
  preset.addEventListener('click', () => {
    absenceSeconds.value = preset.dataset.absenceSeconds;
    updateAbsencePresets();
  });
}

element('camera-settings-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (cameraSettingsBusy) return;
  cameraSettingsBusy = cameraSettingsFields.disabled = true;
  accountMessage('camera-settings-status', 'Đang lưu cài đặt…');
  try {
    await api('/api/account/camera-settings', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({enabled: absenceEnabled.checked, seconds: absenceSeconds.valueAsNumber}),
    });
    accountMessage('camera-settings-status', 'Đã lưu cài đặt.');
  } catch (error) {
    accountMessage('camera-settings-status', error.message);
  } finally {
    cameraSettingsBusy = cameraSettingsFields.disabled = false;
  }
});

const deliveryLabels = {pending: 'Đang xử lý', sent: 'Đã gửi Telegram', unlinked: 'Chưa kết nối Telegram', error: 'Gửi Telegram thất bại'};
const historyDate = element('history-date');
const historyDay = new Intl.DateTimeFormat('vi-VN', {
  weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'Asia/Ho_Chi_Minh',
});
const historyClock = new Intl.DateTimeFormat('vi-VN', {
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23', timeZone: 'Asia/Ho_Chi_Minh',
});
let historyRequest;
let historyPage = 1;

async function loadHistory(page = historyPage) {
  // Hủy yêu cầu cũ khi đổi ngày lọc hoặc chuyển trang.
  historyRequest?.abort();
  const controller = new AbortController();
  historyRequest = controller;
  const reload = element('history-refresh');
  const list = element('history-events');
  const selected = historyDate.value;
  const query = new URLSearchParams({page});
  if (selected) query.set('date', selected);
  element('history-clear').hidden = !selected;
  element('history-pages').hidden = true;
  reload.disabled = true;
  historyMotion?.revert();
  list.replaceChildren();
  accountMessage('history-status', 'Đang tải lịch sử…');
  try {
    const {events, has_more} = await api(`/api/account/history?${query}`, {signal: controller.signal});
    if (historyRequest !== controller) return;
    historyPage = page;
    accountMessage('history-status', events.length ? '' : selected ? 'Không có cảnh báo trong ngày này.'
      : 'Chưa có cảnh báo trong lịch sử.');
    element('history-pages').hidden = page === 1 && !has_more;
    element('history-prev').disabled = page === 1;
    element('history-next').disabled = !has_more;
    element('history-page').textContent = `Trang ${page}`;
    let dayLabel;
    let rows;
    for (const event of events) {
      const occurred = new Date(event.occurred_at);
      const day = historyDay.format(occurred);
      if (day !== dayLabel) {
        const section = document.createElement('section');
        section.className = 'history-day';
        const heading = document.createElement('h2');
        heading.textContent = day;
        rows = document.createElement('ol');
        rows.className = 'panel history-rows';
        section.append(heading, rows);
        list.append(section);
        dayLabel = day;
      }
      const item = document.createElement('li');
      item.className = 'history-event';
      const time = document.createElement('time');
      time.dateTime = event.occurred_at;
      time.textContent = historyClock.format(occurred);
      const detail = document.createElement('div');
      const title = document.createElement('strong');
      title.textContent = event.source === 'camera_absence' ? 'Không thấy người' : 'Nghi té ngã';
      const source = document.createElement('p');
      source.textContent = event.source === 'video_test' ? 'Thử video' : 'Camera';
      detail.append(title, source);
      const delivery = document.createElement('span');
      delivery.className = 'delivery';
      delivery.dataset.status = event.telegram_status;
      delivery.textContent = deliveryLabels[event.telegram_status] || 'Chưa rõ trạng thái';
      item.append(time, detail, delivery);
      // Chỉ tải ảnh khi sự kiện có ảnh và sắp xuất hiện trên màn hình.
      if (event.has_photo) {
        const link = document.createElement('a');
        link.className = 'history-photo';
        link.href = `/api/account/history/${encodeURIComponent(event.id)}/photo`;
        link.target = '_blank';
        link.rel = 'noopener';
        const image = document.createElement('img');
        image.alt = 'Mở ảnh tại mốc cảnh báo';
        image.loading = 'lazy';
        image.addEventListener('load', () => window.ScrollTrigger?.refresh(true), {once: true});
        image.src = link.href;
        link.append(image);
        detail.append(link);
      }
      rows.append(item);
    }
    if (events.length && window.gsap && window.ScrollTrigger) {
      historyMotion = gsap.matchMedia();
      historyMotion.add('(prefers-reduced-motion: no-preference)', () => {
        const rows = Array.from(list.querySelectorAll('.history-event'));
        for (const row of rows.filter(item => item.getBoundingClientRect().top >= window.innerHeight)) {
          gsap.from(row, {
            opacity: 0.65, y: 8, duration: 0.24, ease: 'power1.out', clearProps: 'opacity,transform',
            scrollTrigger: {trigger: row, start: 'top bottom-=16', once: true},
          });
        }
        ScrollTrigger.refresh();
      });
    }
  } catch (error) {
    if (historyRequest === controller && error.name !== 'AbortError') accountMessage('history-status', error.message);
  } finally {
    if (historyRequest === controller) reload.disabled = false;
  }
}

function telegramControls(available, linked) {
  element('telegram-start').hidden = !available || linked;
  element('telegram-test').hidden = !linked;
  element('telegram-unlink').hidden = !linked;
  element('telegram-open').hidden = !available || linked || !telegramStep;
  element('telegram-check').hidden = !available || linked || telegramStep !== 'open';
  element('telegram-confirm').hidden = !available || linked || telegramStep !== 'confirm';
  element('telegram-candidate').hidden = element('telegram-confirm').hidden;
}

async function loadTelegram() {
  try {
    const state = await api('/api/account/telegram');
    if (state.linked) telegramStep = '';
    accountMessage('telegram-status', !state.available ? 'Máy chủ chưa cấu hình bot Telegram.' :
      state.linked ? `Đã kết nối với ${state.label}.` : 'Chưa kết nối Telegram.');
    telegramControls(state.available, state.linked);
  } catch (error) {
    telegramControls(false, false);
    accountMessage('telegram-status', error.message);
  }
}

historyDate.addEventListener('change', () => {
  historyPage = 1;
  loadHistory();
});
element('history-clear').addEventListener('click', () => {
  historyDate.value = '';
  historyDate.focus();
  historyPage = 1;
  loadHistory();
});
element('history-refresh').addEventListener('click', () => loadHistory());
element('history-prev').addEventListener('click', () => loadHistory(historyPage - 1));
element('history-next').addEventListener('click', () => loadHistory(historyPage + 1));

const telegramButtons = ['start', 'check', 'confirm', 'test', 'unlink'].map(action => element('telegram-' + action));
for (const button of telegramButtons) {
  button.addEventListener('click', async () => {
    const action = button.id.slice('telegram-'.length);
    // Khóa các nút để tránh gửi nhiều thao tác Telegram cùng lúc.
    telegramButtons.forEach(item => { item.disabled = true; });
    accountMessage('telegram-message', 'Đang xử lý…');
    try {
      const data = await api('/api/account/telegram/' + action, {method: 'POST'});
      if (action === 'start') {
        element('telegram-open').href = data.url;
        telegramStep = 'open';
        telegramControls(true, false);
        accountMessage('telegram-message', 'Mở bot, bấm Start trong Telegram rồi quay lại kiểm tra kết nối.');
        element('telegram-open').focus();
      } else if (action === 'check') {
        // Hiện tài khoản tìm thấy để người dùng kiểm tra trước khi liên kết.
        if (data.found) {
          telegramStep = 'confirm';
          element('telegram-candidate').textContent = `Telegram đã xác nhận ${data.label}.`;
          telegramControls(true, false);
          accountMessage('telegram-message', 'Kiểm tra đúng tài khoản Telegram của bạn rồi xác nhận.');
          element('telegram-confirm').focus();
        } else accountMessage('telegram-message', 'Chưa thấy xác nhận. Hãy mở bot và bấm Start.');
      } else if (action === 'test') {
        accountMessage('telegram-message', 'Đã gửi tin nhắn thử. Mở Telegram để xem.');
      } else {
        telegramStep = '';
        accountMessage('telegram-message', action === 'unlink' ? 'Đã ngắt kết nối.' : 'Đã liên kết Telegram.');
        await loadTelegram();
      }
    } catch (error) {
      accountMessage('telegram-message', error.message);
    } finally {
      telegramButtons.forEach(item => { item.disabled = false; });
    }
  });
}

api('/api/account').then(data => {
  if (data.user) {
    showSignIn(data.configured);
    showMonitor(data.user);
  } else showSignIn(data.configured);
}).catch(error => accountMessage('account-message', error.message));
