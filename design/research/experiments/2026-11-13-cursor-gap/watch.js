try {
  print("KUESTGAP START");
  workspace.cursorPosChanged.connect(function () {
    try {
      var p = workspace.cursorPos;
      if (p.x < 0 || p.y < 0 || p.x >= 1920 || p.y >= 1080) print("KUESTGAP OUT " + p.x + " " + p.y);
    } catch (e) { print("KUESTGAP ERR " + e); }
  });
} catch (e) { print("KUESTGAP ERR " + e); }
