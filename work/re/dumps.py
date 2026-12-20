import listing
listing.dump(0x60030b00, 200, 'a_sleep_handlers.txt')
listing.dump(0x60031300, 200, 'b_sleeptime.txt')
listing.dump(0x60031400, 200, 'c_backlight.txt')
listing.dump(0x600316c0, 200, 'd_lcd_standby.txt')
listing.dump(0x60031a00, 200, 'e_poweroff.txt')
listing.dump(0x60031e00, 220, 'f_idlebmp.txt')
listing.dump(0x60032000, 200, 'g_lowpower.txt')
print('ok')
