document.addEventListener('DOMContentLoaded', () => {
  const list = document.getElementById('question-list');
  const template = document.getElementById('question-template');
  const add = document.getElementById('add-question');
  if (list && template && add) {
    const renumber = () => list.querySelectorAll('[data-question]').forEach((card, i) => {
      const title = card.querySelector('.question-editor-head strong');
      if (title) title.textContent = `Question ${i + 1}`;
      card.querySelectorAll('input[type="radio"]').forEach(input => {
        input.name = `correct_${i}`;
      });
    });
    renumber();
    add.addEventListener('click', () => {
      if (list.querySelectorAll('[data-question]').length >= 100) return;
      list.appendChild(template.content.cloneNode(true)); renumber();
    });
    list.addEventListener('click', e => {
      if (e.target.classList.contains('remove-question')) {
        e.target.closest('[data-question]').remove(); renumber();
      }
    });
  }
  const timer = document.getElementById('exam-timer');
  const form = document.getElementById('exam-form');
  if (timer && form && window.quizDeadline) {
    const deadline = new Date(window.quizDeadline).getTime();
    let submitted = false;
    const tick = () => {
      const seconds = Math.max(0, Math.floor((deadline - Date.now()) / 1000));
      timer.textContent = `${String(Math.floor(seconds / 60)).padStart(2,'0')}:${String(seconds % 60).padStart(2,'0')}`;
      if (seconds <= 0 && !submitted) { submitted = true; form.submit(); }
    };
    tick(); setInterval(tick, 1000);
  }
});
