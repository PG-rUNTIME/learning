#!/usr/bin/env bash
# Double-click this file to start the Learner Licence platform.
cd "$(dirname "$0")"
./start.sh || { echo; echo "Something went wrong above. Copy the last lines and send them to Claude."; read -r -p "Press Enter to close."; exit 1; }

if [ ! -f backend/.admin-done ]; then
  open "http://localhost:3000/auth/sign-in?mode=create" 2>/dev/null || true
  echo
  echo "Your browser is opening the sign-up page. Create your account there."
  read -r -p "Then type the email you signed up with and press Enter: " EMAIL
  if (cd backend && docker compose exec -T api llb make-admin "$EMAIL"); then
    touch backend/.admin-done
    echo "Done. Refresh the page and you'll see the Admin pages."
  else
    echo "That didn't work. Check the email matches the account you created, then double-click this file again."
  fi
else
  open "http://localhost:3000" 2>/dev/null || true
fi
echo
read -r -p "The platform keeps running in Docker. Press Enter to close this window."
