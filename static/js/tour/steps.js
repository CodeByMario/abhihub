/* AbhiHub product tour: the catalog. Edit copy and order here, not in engine.js.
 * Targets are data-tour attributes. A step whose target is not visible is skipped.
 */
(function () {
  'use strict';
  const q = name => '[data-tour="' + name + '"]';

  const CHAPTERS = {
    home: { path: '/home', label: 'Home', why: 'Your starting point for search and shortcuts.',
      steps: [
      { target: q('home-search'), title: 'Start with a search',
        body: 'Type a subject, code or topic and press Search to try it. The tour waits for you.',
        tryIt: 'Type a topic and press Search' },
      { target: q('home-quick'), title: 'Your shortcuts',
        body: 'Tap any shortcut card to jump straight to papers, notes, syllabus, study kits or your timetable.',
        tryIt: 'Tap any shortcut' }
    ] },
    library: { path: '/library', label: 'Library', why: 'Every paper, note and syllabus in one catalog.',
      steps: [
      { target: q('lib-pills'), title: 'Narrow it down',
        body: 'Switch between papers, notes and more without sifting through everything.',
        tryIt: 'Tap a category' }
    ] },
    kit: { path: '/study-kit/', label: 'Study Kit', why: 'Your revision workspace, organised by subject.',
      steps: [
      { target: q('kit-filters'), title: 'One subject, one place',
        body: 'Your materials for each subject are gathered here, ready to revise side by side.',
        tryIt: 'Tap a filter' },
      { target: q('kit-locked'), title: 'Unlock Study Kit',
        body: 'Study Kit opens with Premium or by sharing an upload. These are your options.' }
    ] },
    timetable: { path: '/timetables', label: 'Timetable', why: 'Exam dates, classes and your study plan.',
      steps: [
      { target: q('tt-tabs'), title: 'Exams, classes, plan',
        body: 'See what is coming and turn your exam date into a daily study plan.',
        tryIt: 'Tap a tab' },
      { target: q('tt-group'), title: 'Make it yours',
        body: 'Set your college and section once so the dates shown are the ones that apply to you.',
        tryIt: 'Tap to set your group' }
    ] },
    upload: { path: '/upload', label: 'Upload', why: 'Where you add your own notes and papers.',
      steps: [
      { target: q('up-drop'), title: 'Share your notes',
        body: 'Add a PDF or photo, or try a sample paper. You review the details before anything is submitted.',
        tryIt: 'Tap Try a sample paper or Choose file' }
    ] },
    trend: { path: '/trend', label: 'Trend', why: 'What students are reading right now.',
      steps: [
      { target: q('trend-controls'), title: 'See what campus is reading',
        body: 'Switch timeframes or filter by channels, students, colleges and files.',
        tryIt: 'Tap a timeframe or category' }
    ] },
    creator: { path: '/creator-hub', label: 'Creator Hub', why: 'How your shared files are doing.',
      steps: [
      { target: q('creator-range'), title: 'Track your earnings',
        body: 'Switch between 7D, 30D and All to inspect your payout trend.',
        tryIt: 'Tap 7D, 30D or All' }
    ] },
    finish: { path: '/settings', label: 'All set', why: 'Last stop: your account and this tour.',
      steps: [
      { target: q('settings'), title: 'You are ready',
        body: 'Tap any section to manage your account. To replay this tour later, open Help and choose Take the tour.',
        tryIt: 'Tap any section' }
    ] }
  };

  // The goal picked in the welcome sheet decides what comes first.
  const ORDER = {
    find: ['home', 'library', 'kit', 'timetable', 'upload', 'trend', 'creator', 'finish'],
    exam: ['home', 'kit', 'timetable', 'library', 'trend', 'upload', 'creator', 'finish'],
    share: ['home', 'upload', 'creator', 'library', 'kit', 'timetable', 'trend', 'finish'],
    teach: ['home', 'creator', 'upload', 'library', 'kit', 'timetable', 'trend', 'finish']
  };

  window.AbhiTourSteps = goal => (ORDER[goal] || ORDER.find).flatMap(key => {
    const c = CHAPTERS[key];
    return c.steps.map(s => Object.assign({ path: c.path, chapter: c.label, why: c.why }, s));
  });
})();
