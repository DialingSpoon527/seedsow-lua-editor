# Type the uploader with a rooted Android phone

Use a **rooted Android phone and a USB data cable**. The phone acts as a USB keyboard and types the uploader into the editor's **Keyboard +** dialog, one entry at a time. You open each dialog with your ordinary controller.

First finish [Prepare your computer and editor](02-existing-editor.md). You need the generated **build/ONE_ENTRY_PER_LINE.txt** and your uploader slot number. The script types that file as it is, so your own address, port and slot are already in it.

**This method was reported working on a Switch 2. The phone cannot see the console screen, so check the result there.** Behavior on other phones and on Switch 1 has not been established.

## 1. Gather what you need

- A rooted phone whose kernel supports USB gadget HID. The reported phone was a Redmi K20 / Mi 9T on LineageOS 23.2 (Android 16), rooted with Magisk.
- [USB Gadget Tool](https://f-droid.org/en/packages/net.tjado.usbgadget/), which creates the phone's keyboard device, `/dev/hidg0`.
- [Termux](https://f-droid.org/packages/com.termux/), which runs the Python script on the phone.
- A way to copy two files to the phone, such as USB file transfer or `adb`.
- A USB-A to USB-C data cable, to connect the phone to a USB-A port on the console dock.

Use the dock's USB-A port. Connecting the phone straight to the console's USB-C port can leave the two devices disagreeing about which one is the host.

### Check that your phone supports it

Not every rooted phone can act as a USB keyboard. It depends on the kernel, so the same model can differ between ROMs.

1. Open USB Gadget Tool, allow root access and select the **Device Info** tab.
2. Find **CONFIG_USB_CONFIGFS_F_HID**.

| Value | Meaning |
| --- | --- |
| **Yes** | The kernel includes USB keyboard support. Continue with the guide. |
| **Not set** | This kernel cannot do it. Use another ROM or kernel, or [another entry method](02-existing-editor.md#7-choose-one-entry-method). |
| Not listed | The kernel may not publish its settings. The one-key test in step 4 will settle it. |

You can run the same check in Termux. `CONFIG_USB_CONFIGFS_F_HID=y` means **Yes**.

```sh
su -c 'zcat /proc/config.gz | grep CONFIGFS_F_HID'
```

## 2. Copy the files to the phone

1. On your computer, find **android/android_hid_typer.py** and **build/ONE_ENTRY_PER_LINE.txt** in the installer folder.
2. Copy both files to the phone's **Downloads** folder, any way you like. Keep the filenames unchanged and both files together.

   If you use `adb`, open a terminal in the installer folder and run these commands one at a time. [Google's adb guide](https://developer.android.com/tools/adb) has the download and explains how to turn on USB debugging.

   ```sh
   adb push android/android_hid_typer.py /sdcard/Download/
   adb push build/ONE_ENTRY_PER_LINE.txt /sdcard/Download/
   ```

3. In Termux on the phone, update its packages and install Python. If it asks about a configuration file, press N, then Enter to accept the default.

   ```sh
   pkg update && pkg upgrade -y
   pkg install python -y
   python --version
   ```

   If the last command does not print a Python version, run the install line again.
4. Check that Termux has root access. Allow the request if your root manager shows one.

   ```sh
   su -c id
   ```

5. Look for `uid=0(root)`. If it says **Permission denied**, open your root manager, allow Termux and run it again. Reinstalling Termux can reset this permission.

## 3. Connect the phone to the console

1. In the console's controller settings, set **USB Keyboard** to **English (US)**. Other layouts type the wrong punctuation.
2. Unplug the phone from the computer if it is connected.
3. Open USB Gadget Tool and allow root access. Tap the **+** icon and add **Mouse & Keyboard**.
4. Find the new gadget in the list, ending in `/keyboard/`, and turn on its switch. This replaces the phone's normal USB functions, including `adb`, while it is on.
5. Connect the phone to a USB-A port on the dock. Leave the phone's USB setting on **No data transfer**. A "Couldn't switch" message after tapping **Connected device** is expected on this port.

A phone restart removes the gadget. Add it and turn it on again afterward.

## 4. Test one key

1. Follow [Open an empty file](03-manual-entry.md#1-open-an-empty-file) to set up your uploader slot, filename and **TEXT** mode.
2. Select **Keyboard +** and leave the dialog open.
3. In Termux, check the keyboard device. The line should start with `c`.

   ```sh
   su -c 'ls -l /dev/hidg0'
   ```

   If the device is missing, go back to step 3 and check the gadget.
4. Run this. It presses and releases the **a** key.

   ```sh
   su -c 'printf "\x00\x00\x04\x00\x00\x00\x00\x00" > /dev/hidg0 && printf "\x00\x00\x00\x00\x00\x00\x00\x00" > /dev/hidg0'
   ```

5. Look for one **a** in the dialog, then cancel the dialog. The buffer should still say **0 bytes**.
6. If nothing appears, stop and check the cable, the dock port and that the gadget's switch is still on.

If Termux reports **Permission denied** even though `su -c id` works, SELinux may be blocking your root shell. Run `su -c "setenforce 0"` and test again. This turns off a protection for the whole phone, so turn it back on in step 6.

## 5. Type the uploader

1. Start the script in Termux.

   ```sh
   su -c "/data/data/com.termux/files/usr/bin/python /sdcard/Download/android_hid_typer.py"
   ```

   Keep the `su -c` part. The keyboard device is only available to root.
2. On the console, select **Keyboard +**.
3. Press Enter in Termux. The script types one entry, then presses Enter twice to submit the dialog.
4. Wait for the dialog to close and check that the text was inserted.
5. Repeat until every entry is sent. Select **Save file** periodically.

The typing takes about six minutes in total, plus the time you spend opening each dialog.

| Command at the prompt | Result |
| --- | --- |
| Enter | Type and submit the entry shown |
| `r` | Go back one entry without typing it |
| `j 45` | Go to entry 45 without typing it |
| `q` | Quit |

If an entry goes wrong, delete its text on the console before sending it again. The script inserts text and cannot tell what is already there. To redo the last entry after the script finishes, start it again and use `j` with that entry's number.

The script also accepts a folder of numbered `.txt` files, such as the chunks from [RealRobertBrownieJr's Plume guide](https://github.com/RealRobertBrownieJr/seedsow-artemis-plume-installer). Put your own settings in those files first, and add the folder's path to the end of the command.

## 6. Check the result and clean up

1. Follow [Check the result](03-manual-entry.md#3-check-the-result), including the final byte count and **Save + publish**.
2. In USB Gadget Tool, turn the gadget's switch off. Restart the phone if its normal USB functions do not come back.
3. If you ran `setenforce 0`, run `su -c "setenforce 1"` in Termux.
4. Continue with [Install and open Artemis](08-finish-installation.md).

## Optional: run it from your computer

SSH lets you leave the phone beside the dock and press Enter on your computer instead. Use it on a trusted network.

1. In Termux, install the SSH server, choose a password and start it. `whoami` prints your Termux username.

   ```sh
   pkg install -y openssh
   passwd
   sshd
   whoami
   ```

2. Find the phone's Wi-Fi address in its network settings.
3. On your computer, connect with your own values. Termux uses port **8022**.

   ```sh
   ssh -p 8022 TERMUX_USER@PHONE_IP
   ```

4. Run the commands from steps 3 to 6 in that session. When you finish, stop the server with `pkill sshd`.
