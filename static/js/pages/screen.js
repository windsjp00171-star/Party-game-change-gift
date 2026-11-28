(function () {
  "use strict";
  const code = PR.pageCode();
  startSync(code, { onState: PartyView.renderBasics });
})();
