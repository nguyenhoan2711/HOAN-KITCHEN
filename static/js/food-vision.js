(() => {
  const MAX_ORIGINAL_SIZE = 250 * 1024 * 1024;
  const MAX_UPLOAD_SIZE = 4.5 * 1024 * 1024;
  const MAX_IMAGE_DIMENSION = 1800;
  const MIME_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);
  const CATEGORIES = {
    meat: 'Thịt',
    fish_seafood: 'Cá / hải sản',
    vegetable: 'Rau củ',
    fruit: 'Trái cây',
    seasoning: 'Gia vị',
    bakery: 'Bánh',
    beverage: 'Đồ uống',
    other: 'Thực phẩm khác'
  };

  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error('Trình duyệt không đọc được ảnh này.'));
      image.src = url;
    });
  }

  function encodeJpeg(canvas, quality) {
    return new Promise((resolve, reject) => {
      canvas.toBlob(
        (blob) => blob ? resolve(blob) : reject(new Error('Không thể tối ưu ảnh trên thiết bị này.')),
        'image/jpeg',
        quality
      );
    });
  }

  async function compressImage(image, originalFile) {
    const largestSide = Math.max(image.naturalWidth, image.naturalHeight);
    if (!largestSide || image.naturalWidth * image.naturalHeight > 100_000_000) {
      throw new Error('Ảnh có độ phân giải vượt mức hỗ trợ. Hãy chọn ảnh nhỏ hơn.');
    }
    if (originalFile.size <= MAX_UPLOAD_SIZE && largestSide <= MAX_IMAGE_DIMENSION) {
      const sourceBytes = await originalFile.arrayBuffer();
      return new File([sourceBytes], originalFile.name, {
        type: originalFile.type || 'image/jpeg',
        lastModified: originalFile.lastModified
      });
    }

    const scale = Math.min(1, MAX_IMAGE_DIMENSION / largestSide);
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const context = canvas.getContext('2d');
    if (!context) throw new Error('Trình duyệt không thể tối ưu ảnh.');
    context.fillStyle = '#ffffff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);

    let blob;
    for (const quality of [0.9, 0.84, 0.78, 0.72, 0.66]) {
      blob = await encodeJpeg(canvas, quality);
      if (blob.size <= MAX_UPLOAD_SIZE) break;
    }
    if (!blob || blob.size > MAX_UPLOAD_SIZE) {
      throw new Error('Không thể nén ảnh xuống dưới 4,5 MB. Hãy chọn ảnh khác.');
    }

    const baseName = originalFile.name.replace(/\.[^.]+$/, '') || 'food-image';
    return new File([blob], `${baseName}.jpg`, {type: 'image/jpeg', lastModified: Date.now()});
  }

  function createPanel(container, icon, title) {
    const panel = document.createElement('section');
    panel.className = 'hk-vision-panel';
    const heading = document.createElement('h3');
    heading.className = 'hk-vision-panel-title';
    const mark = document.createElement('span');
    mark.className = 'hk-vision-panel-icon';
    mark.setAttribute('aria-hidden', 'true');
    mark.textContent = icon;
    heading.append(mark, document.createTextNode(title));
    panel.append(heading);
    container.append(panel);
    return panel;
  }

  function addText(parent, text, className) {
    const paragraph = document.createElement('p');
    if (className) paragraph.className = className;
    paragraph.textContent = text || '';
    parent.append(paragraph);
    return paragraph;
  }

  function confidenceInfo(value) {
    if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value > 1) return null;
    const percent = Math.round(value * 100);
    if (percent >= 90) return {percent, label: 'Độ tin cậy cao', tone: 'high'};
    if (percent >= 70) return {percent, label: 'Độ tin cậy khá', tone: 'good'};
    if (percent >= 50) return {percent, label: 'Độ tin cậy trung bình', tone: 'medium'};
    return {percent, label: 'Độ tin cậy thấp', tone: 'low'};
  }

  function addConfidenceRow(parent, name, value) {
    const row = document.createElement('div');
    row.className = 'hk-confidence-row';
    const heading = document.createElement('div');
    heading.className = 'hk-confidence-heading';
    const itemName = document.createElement('span');
    itemName.className = 'hk-confidence-name';
    itemName.textContent = name;
    const score = document.createElement('span');
    score.className = 'hk-confidence-score';
    heading.append(itemName, score);
    row.append(heading);

    const info = confidenceInfo(value);
    if (!info) {
      score.classList.add('is-unknown');
      score.textContent = 'Chưa xác định';
      parent.append(row);
      return;
    }

    score.textContent = `${info.percent}% · ${info.label}`;
    const meter = document.createElement('div');
    meter.className = 'hk-confidence-meter';
    meter.setAttribute('role', 'progressbar');
    meter.setAttribute('aria-label', `${name}: mức tin cậy AI ${info.percent}%, ${info.label}`);
    meter.setAttribute('aria-valuemin', '0');
    meter.setAttribute('aria-valuemax', '100');
    meter.setAttribute('aria-valuenow', String(info.percent));
    const fill = document.createElement('span');
    fill.className = `hk-confidence-fill is-${info.tone}`;
    fill.style.width = `${info.percent}%`;
    meter.append(fill);
    row.append(meter);
    parent.append(row);
  }

  function addIngredientGroup(parent, title, ingredients, role) {
    const group = document.createElement('div');
    group.className = 'hk-vision-ingredient-group';
    const heading = document.createElement('h4');
    heading.textContent = title;
    group.append(heading);

    const list = document.createElement('div');
    list.className = 'hk-vision-ingredient-list';
    for (const food of ingredients) {
      const row = document.createElement('div');
      row.className = 'hk-vision-ingredient-row';
      row.dataset.foodRole = role;
      const input = document.createElement('input');
      input.type = 'text';
      input.className = 'form-control';
      input.value = food.name || '';
      input.maxLength = 100;
      input.setAttribute('aria-label', `Chỉnh sửa nguyên liệu: ${food.name || 'chưa có tên'}`);
      input.dataset.foodName = '';
      const category = document.createElement('span');
      category.className = 'hk-vision-category';
      category.textContent = CATEGORIES[food.category] || (food.category || 'Chưa phân loại');
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'hk-vision-remove';
      remove.textContent = '×';
      remove.setAttribute('aria-label', `Xóa nguyên liệu ${food.name || ''}`);
      remove.addEventListener('click', () => row.remove());
      row.append(input, category, remove);
      list.append(row);
    }
    if (!ingredients.length) {
      addText(list, 'AI chưa xác định được thành phần ở nhóm này.', 'hk-vision-empty');
    }
    group.append(list);
    parent.append(group);
    return list;
  }

  function renderUnrecognized(container, data) {
    const panel = createPanel(container, '◉', 'KẾT QUẢ NHẬN DIỆN');
    addText(panel, data.message || 'AI chưa thể xác nhận đây là ảnh thực phẩm.');
    const confidencePanel = createPanel(container, '◷', 'ĐỘ TIN CẬY NHẬN DIỆN AI');
    addConfidenceRow(confidencePanel, 'Mức tin cậy tổng thể', data.confidence);
    addText(
      confidencePanel,
      'Phần trăm là mức ước tính do AI tự đánh giá, không phải độ chính xác đã được kiểm chứng.',
      'hk-vision-disclaimer'
    );
  }

  function renderResult(container, data) {
    container.replaceChildren();

    if (!data.recognized) {
      renderUnrecognized(container, data);
      addActions(container, false);
      return;
    }

    const dishPanel = createPanel(container, '✦', 'TÊN MÓN ĂN');
    const dishInput = document.createElement('input');
    dishInput.type = 'text';
    dishInput.className = 'form-control hk-vision-dish-input';
    dishInput.maxLength = 180;
    dishInput.value = data.dish_name || '';
    dishInput.placeholder = 'AI chưa xác định được tên món';
    dishInput.setAttribute('aria-label', 'Chỉnh sửa tên món ăn');
    dishInput.dataset.dishName = '';
    dishPanel.append(dishInput);
    addText(dishPanel, `Nhóm món: ${data.dish_category || 'Chưa xác định'}`, 'hk-vision-category-line');

    const ingredientPanel = createPanel(container, '♧', 'DANH SÁCH NGUYÊN LIỆU');
    const primary = Array.isArray(data.foods) ? data.foods.filter((food) => food.role === 'primary') : [];
    const secondary = Array.isArray(data.foods) ? data.foods.filter((food) => food.role === 'secondary') : [];
    const uncertainFoods = Array.isArray(data.foods) ? data.foods.filter((food) => food.role === 'uncertain') : [];
    addIngredientGroup(ingredientPanel, 'Nguyên liệu chính', primary, 'primary');
    const secondaryList = addIngredientGroup(ingredientPanel, 'Nguyên liệu phụ', secondary, 'secondary');
    const uncertain = [...uncertainFoods];
    const knownNames = new Set(uncertain.map((food) => (food.name || '').trim().toLocaleLowerCase()));
    for (const component of (Array.isArray(data.uncertain_components) ? data.uncertain_components : [])) {
      const name = (component.name || '').trim();
      if (name && !knownNames.has(name.toLocaleLowerCase())) {
        uncertain.push({...component, category: 'other'});
        knownNames.add(name.toLocaleLowerCase());
      }
    }
    addIngredientGroup(ingredientPanel, 'Thành phần chưa xác định chắc chắn', uncertain, 'uncertain');

    const addIngredient = document.createElement('button');
    addIngredient.type = 'button';
    addIngredient.className = 'hk-vision-add-ingredient';
    addIngredient.textContent = '+ Thêm nguyên liệu';
    addIngredient.addEventListener('click', () => {
      const list = secondaryList;
      list.querySelector('.hk-vision-empty')?.remove();
      addIngredientGroupRow(list, {name: '', category: 'other'}, 'secondary');
    });
    ingredientPanel.append(addIngredient);

    const confidencePanel = createPanel(container, '◷', 'ĐỘ TIN CẬY NHẬN DIỆN AI');
    addConfidenceRow(confidencePanel, 'Nhận diện tổng thể', data.confidence);
    addConfidenceRow(confidencePanel, `Tên món: ${data.dish_name || 'Chưa xác định'}`, data.dish_name_confidence);
    for (const food of (Array.isArray(data.foods) ? data.foods : [])) {
      addConfidenceRow(confidencePanel, food.name || 'Thành phần chưa rõ', food.confidence);
    }
    for (const component of (Array.isArray(data.uncertain_components) ? data.uncertain_components : [])) {
      if (component.name && !uncertainFoods.some((food) => food.name === component.name)) {
        addConfidenceRow(confidencePanel, `${component.name} (chưa xác định chắc chắn)`, component.confidence);
      }
    }
    addText(
      confidencePanel,
      'Các phần trăm là mức ước tính do AI tự đánh giá từ hình ảnh; không phải độ chính xác đã được kiểm chứng.',
      'hk-vision-disclaimer'
    );

    const descriptionPanel = createPanel(container, '◉', 'MÔ TẢ HÌNH ẢNH');
    addText(descriptionPanel, data.description || 'AI chưa tạo được mô tả cho ảnh này.');

    const relatedPanel = createPanel(container, '⌕', 'GỢI Ý CÔNG THỨC LIÊN QUAN');
    if (Array.isArray(data.dish_suggestions) && data.dish_suggestions.length) {
      addText(relatedPanel, `Món gợi ý: ${data.dish_suggestions.join(', ')}`);
    }
    if (Array.isArray(data.search_keywords) && data.search_keywords.length) {
      addText(relatedPanel, `Từ khóa: ${data.search_keywords.join(', ')}`);
    }
    if (Array.isArray(data.recipe_matches) && data.recipe_matches.length) {
      const matches = document.createElement('ul');
      matches.className = 'hk-vision-recipe-matches';
      for (const recipe of data.recipe_matches) {
        const item = document.createElement('li');
        const link = document.createElement('a');
        link.href = recipe.url;
        link.textContent = recipe.title;
        item.append(link);
        matches.append(item);
      }
      relatedPanel.append(matches);
    } else {
      addText(relatedPanel, 'Có thể tìm kiếm nhanh hoặc chỉnh sửa tên/nguyên liệu trước khi tìm.');
    }
    addActions(container);
  }

  function addIngredientGroupRow(list, food, role) {
    const row = document.createElement('div');
    row.className = 'hk-vision-ingredient-row';
    row.dataset.foodRole = role;
    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'form-control';
    input.value = food.name || '';
    input.maxLength = 100;
    input.setAttribute('aria-label', 'Chỉnh sửa tên nguyên liệu');
    input.dataset.foodName = '';
    const category = document.createElement('span');
    category.className = 'hk-vision-category';
    category.textContent = CATEGORIES[food.category] || 'Chưa phân loại';
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'hk-vision-remove';
    remove.textContent = '×';
    remove.setAttribute('aria-label', `Xóa nguyên liệu ${food.name || ''}`);
    remove.addEventListener('click', () => row.remove());
    row.append(input, category, remove);
    list.append(row);
    input.focus();
  }

  function addActions(container, showSearch = true) {
    const actions = document.createElement('div');
    actions.className = 'hk-vision-actions';
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'btn-outline-gold';
    retry.textContent = 'Thử nhận diện lại';
    retry.dataset.retryRecognition = '';
    actions.append(retry);
    if (showSearch) {
      const search = document.createElement('button');
      search.type = 'button';
      search.className = 'btn-primary-dark';
      search.textContent = 'Tìm công thức món ăn này';
      search.dataset.findRecipe = '';
      actions.append(search);
    }
    container.append(actions);
  }

  function recipeSearchTerm(container) {
    const dishName = container.querySelector('[data-dish-name]')?.value.trim();
    if (dishName) return dishName;
    return [...container.querySelectorAll('[data-food-name]')]
      .map((input) => input.value.trim())
      .filter(Boolean)
      .slice(0, 4)
      .join(' ');
  }

  function serverErrorMessage(status, data) {
    if (data && data.error) return data.error;
    if (status === 400) return 'Ảnh không hợp lệ. Hãy chọn JPG, JPEG, PNG hoặc WebP.';
    if (status === 401 || status === 403) return 'Dịch vụ AI chưa được cấp quyền. Hãy kiểm tra cấu hình máy chủ.';
    if (status === 413) return 'Ảnh vượt giới hạn tải lên dù đã nén. Hãy chọn ảnh khác.';
    if (status === 429) return 'OpenAI đang giới hạn yêu cầu hoặc tài khoản đã hết hạn mức/credit. Vui lòng kiểm tra billing rồi thử lại.';
    if (status === 500) return 'Máy chủ gặp lỗi khi phân tích ảnh. Vui lòng thử lại sau.';
    if (status === 502 || status === 503) return 'OpenAI hiện không khả dụng. Hãy kiểm tra khóa API và hạn mức.';
    if (status === 504) return 'OpenAI phản hồi quá thời gian chờ. Vui lòng thử lại.';
    return 'Không thể phân tích ảnh. Vui lòng thử lại.';
  }

  for (const form of document.querySelectorAll('[data-food-vision-form]')) {
    const input = form.querySelector('[data-food-vision-input]');
    const preview = form.querySelector('[data-food-vision-preview]');
    const status = form.querySelector('[data-food-vision-status]');
    const result = form.querySelector('[data-food-vision-result]');
    const resultContent = form.querySelector('[data-food-vision-result-content]');
    let previewUrl = '';
    let activeController = null;
    let requestId = 0;

    function showResultState(message, alertClass) {
      result.classList.remove('d-none');
      resultContent.replaceChildren();
      status.className = `hk-vision-status alert ${alertClass}`;
      status.textContent = message;
    }

    function showError(message) {
      showResultState(message, 'alert-warning');
    }

    input.addEventListener('change', async () => {
      const currentRequestId = ++requestId;
      if (activeController) activeController.abort();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = '';
      preview.removeAttribute('src');
      preview.classList.add('d-none');
      resultContent.replaceChildren();
      result.classList.add('d-none');
      status.className = 'hk-vision-status d-none';
      status.textContent = '';

      const originalFile = input.files && input.files[0];
      if (!originalFile) return;
      const extensionIsAllowed = /\.(jpe?g|png|webp)$/i.test(originalFile.name);
      if ((originalFile.type && !MIME_TYPES.has(originalFile.type)) || !extensionIsAllowed) {
        input.value = '';
        showError('Tệp không hợp lệ. Hãy chọn ảnh JPG, JPEG, PNG hoặc WebP.');
        return;
      }
      if (originalFile.size > MAX_ORIGINAL_SIZE) {
        input.value = '';
        showError('Ảnh gốc vượt quá 250 MB. Hãy chọn ảnh nhỏ hơn.');
        return;
      }

      previewUrl = URL.createObjectURL(originalFile);
      preview.src = previewUrl;
      preview.classList.remove('d-none');
      showResultState('Đang tối ưu ảnh trước khi gửi phân tích…', 'alert-info');

      try {
        const image = await loadImage(previewUrl);
        const compressedFile = await compressImage(image, originalFile);
        if (currentRequestId !== requestId) return;
        status.textContent = `Đang phân tích ảnh (${(originalFile.size / 1024 / 1024).toFixed(1)} MB → ${(compressedFile.size / 1024 / 1024).toFixed(1)} MB)…`;

        const payload = new FormData(form);
        payload.set('image', compressedFile, compressedFile.name);
        activeController = new AbortController();
        const response = await fetch(form.action, {
          method: 'POST',
          body: payload,
          headers: {'X-Requested-With': 'XMLHttpRequest'},
          signal: activeController.signal
        });
        const data = await response.json().catch(() => ({}));
        if (currentRequestId !== requestId) return;
        if (!response.ok) throw new Error(serverErrorMessage(response.status, data));

        status.className = 'hk-vision-status alert alert-success';
        status.textContent = 'Đã phân tích xong. Kết quả chỉ mang tính gợi ý.';
        renderResult(resultContent, data);
      } catch (error) {
        if (error.name === 'AbortError' || currentRequestId !== requestId) return;
        showError(error instanceof TypeError
          ? 'Không kết nối được tới máy chủ. Hãy kiểm tra mạng rồi thử lại.'
          : error.message || 'Không thể phân tích ảnh. Vui lòng thử lại.');
      }
    });

    form.addEventListener('click', (event) => {
      const retry = event.target.closest('[data-retry-recognition]');
      if (retry) {
        input.value = '';
        input.click();
        return;
      }

      const findRecipe = event.target.closest('[data-find-recipe]');
      if (!findRecipe) return;
      const query = recipeSearchTerm(result);
      if (!query) {
        showError('Hãy nhập tên món ăn hoặc ít nhất một nguyên liệu để tìm công thức.');
        return;
      }
      const searchUrl = new URL(form.dataset.searchBase, window.location.origin);
      searchUrl.searchParams.set('q', query);
      window.location.assign(searchUrl.toString());
    });
  }
})();
