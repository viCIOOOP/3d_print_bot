import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler, ConversationHandler

# Включаем логирование
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Состояния
WAITING_FOR_MODEL = 1

# ВАШИ ДАННЫЕ
ADMIN_CHAT_ID = "1478646361"  # Ваш ID
BOT_TOKEN = "8785870088:AAFapx9UVlVQnSC6yActl_oiJ82iuT45m5s"  # Ваш токен

# База данных активных чатов и пользователей
active_chats = {}  # {user_id: {'name': 'Имя', 'username': '@user', 'status': 'waiting/chatting'}}
user_context = {}  # {user_id: текущее состояние}
admin_current_chat = None  # ID пользователя, с которым сейчас общается админ

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    user = update.effective_user
    
    # Сохраняем информацию о пользователе
    if user.id not in active_chats and str(user.id) != ADMIN_CHAT_ID:
        active_chats[user.id] = {
            'name': user.full_name,
            'username': f"@{user.username}" if user.username else "нет username",
            'status': 'active',
            'first_seen': update.message.date
        }
    
    # Создаем клавиатуру для пользователей
    keyboard = [
        [InlineKeyboardButton("📦 Готовые изделия", callback_data='ready_products')],
        [InlineKeyboardButton("🖨️ 3D печать на заказ", callback_data='custom_print')],
        [InlineKeyboardButton("🆘 Поддержка", callback_data='support')],
        [InlineKeyboardButton("💬 Связаться с администратором", callback_data='contact_admin')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "👋 Добро пожаловать в магазин 3D печати!\n\n"
        "Выберите интересующий вас раздел:",
        reply_markup=reply_markup
    )
    
    # Уведомляем админа о новом пользователе
    if str(user.id) != ADMIN_CHAT_ID:
        await context.bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text=f"👤 Новый пользователь!\n\n"
                 f"Имя: {user.full_name}\n"
                 f"Username: @{user.username if user.username else 'нет'}\n"
                 f"ID: {user.id}\n\n"
                 f"Всего пользователей: {len(active_chats)}"
        )

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Панель администратора (только для админа)"""
    user = update.effective_user
    
    if str(user.id) != ADMIN_CHAT_ID:
        return
    
    # Создаем список активных пользователей
    text = "👥 **Активные пользователи:**\n\n"
    
    if len(active_chats) == 0:
        text += "Нет активных пользователей"
    else:
        for uid, data in active_chats.items():
            text += f"• {data['name']} ({data['username']})\n"
            text += f"  ID: {uid}\n"
            if uid == admin_current_chat:
                text += f"  ✅ **Сейчас в чате**\n"
            text += "\n"
    
    # Создаем клавиатуру для выбора пользователя
    keyboard = []
    for uid, data in list(active_chats.items())[:10]:  # Показываем первых 10
        if uid != admin_current_chat:
            keyboard.append([InlineKeyboardButton(
                f"💬 Чат с {data['name']}", 
                callback_data=f"select_user_{uid}"
            )])
    
    if admin_current_chat:
        keyboard.append([InlineKeyboardButton("❌ Завершить текущий чат", callback_data="end_current_chat")])
    
    keyboard.append([InlineKeyboardButton("🔄 Обновить список", callback_data="refresh_users")])
    keyboard.append([InlineKeyboardButton("◀️ Назад", callback_data="back_to_main")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик нажатий на кнопки"""
    query = update.callback_query
    user = query.from_user
    await query.answer()
    
    # Проверяем, админ ли это
    is_admin = str(user.id) == ADMIN_CHAT_ID
    
    # Обработка выбора пользователя для чата (только для админа)
    if is_admin and query.data.startswith('select_user_'):
        user_id = int(query.data.replace('select_user_', ''))
        await select_user_for_chat(update, context, user_id)
        return
    
    # Обработка завершения текущего чата
    if is_admin and query.data == 'end_current_chat':
        await end_current_chat(update, context)
        return
    
    # Обновление списка пользователей
    if is_admin and query.data == 'refresh_users':
        await admin_panel(update, context)
        return
    
    # Обычные кнопки для всех
    if query.data == 'ready_products':
        await show_products(query, context)
    elif query.data == 'custom_print':
        await custom_print_start(update, context)
    elif query.data == 'support':
        await support_handler(query, context)
    elif query.data == 'contact_admin':
        await contact_admin(query, context)
    elif query.data.startswith('buy_'):
        await process_purchase(update, context)
    elif query.data == 'back_to_main':
        await back_to_main(update, context)

async def select_user_for_chat(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int):
    """Выбор пользователя для чата"""
    global admin_current_chat
    
    query = update.callback_query
    
    if user_id in active_chats:
        admin_current_chat = user_id
        user_data = active_chats[user_id]
        
        await query.message.reply_text(
            f"✅ Теперь вы в чате с **{user_data['name']}**\n\n"
            f"Все ваши сообщения будут отправляться этому пользователю.\n"
            f"Чтобы завершить чат, нажмите кнопку 'Завершить чат' в меню.",
            parse_mode='Markdown'
        )
        
        # Уведомляем пользователя
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="👤 **Администратор присоединился к чату!**\n\n"
                     "Теперь вы можете общаться напрямую. Просто пишите сообщения.",
                parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Не удалось уведомить пользователя: {e}")
    else:
        await query.message.reply_text("❌ Пользователь больше не активен")

async def end_current_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Завершение текущего чата"""
    global admin_current_chat
    
    query = update.callback_query
    
    if admin_current_chat:
        user_id = admin_current_chat
        admin_current_chat = None
        
        # Уведомляем пользователя
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="👋 **Чат с администратором завершен.**\n\n"
                     "Если у вас появятся вопросы, вы можете снова связаться с нами.",
                parse_mode='Markdown'
            )
        except:
            pass
        
        await query.message.reply_text("✅ Чат завершен")
    else:
        await query.message.reply_text("Нет активного чата")

async def handle_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка всех сообщений"""
    global admin_current_chat
    
    user = update.effective_user
    message = update.message.text if update.message.text else "Файл или другое сообщение"
    is_admin = str(user.id) == ADMIN_CHAT_ID
    
    # Если это админ
    if is_admin:
        if admin_current_chat:
            # Отправляем сообщение выбранному пользователю
            try:
                await context.bot.send_message(
                    chat_id=admin_current_chat,
                    text=f"👤 **Администратор:** {message}"
                )
                await update.message.reply_text("✅ Сообщение отправлено")
            except Exception as e:
                await update.message.reply_text(f"❌ Ошибка: {e}")
        else:
            # Если админ не в чате, показываем панель
            await update.message.reply_text(
                "👋 Вы не в чате с пользователем.\n"
                "Используйте /admin чтобы выбрать пользователя для общения."
            )
    
    # Если это обычный пользователь
    else:
        if admin_current_chat == user.id:
            # Отправляем сообщение админу
            try:
                await context.bot.send_message(
                    chat_id=ADMIN_CHAT_ID,
                    text=f"💬 **{user.full_name}:** {message}"
                )
                await update.message.reply_text("✅ Сообщение отправлено администратору")
            except Exception as e:
                await update.message.reply_text(f"❌ Ошибка: {e}")
        else:
            # Если пользователь не в активном чате
            await update.message.reply_text(
                "📝 Ваше сообщение сохранено.\n"
                "Администратор ответит, когда освободится.\n\n"
                "Чтобы начать чат, нажмите кнопку '💬 Связаться с администратором'"
            )
            
            # Уведомляем админа
            await context.bot.send_message(
                chat_id=ADMIN_CHAT_ID,
                text=f"📨 **Новое сообщение от {user.full_name}**\n\n"
                     f"ID: {user.id}\n"
                     f"Сообщение: {message}\n\n"
                     f"Ответить: /select_{user.id}"
            )

async def contact_admin(query, context):
    """Запрос на связь с администратором"""
    user = query.from_user
    
    # Добавляем пользователя в активные
    if user.id not in active_chats:
        active_chats[user.id] = {
            'name': user.full_name,
            'username': f"@{user.username}" if user.username else "нет username",
            'status': 'waiting'
        }
    
    await query.message.reply_text(
        "✅ **Запрос отправлен!**\n\n"
        "Администратор получил уведомление и скоро ответит вам.\n"
        "Как только администратор присоединится к чату, вы сможете общаться.",
        parse_mode='Markdown'
    )
    
    # Уведомляем админа
    await context.bot.send_message(
        chat_id=ADMIN_CHAT_ID,
        text=f"🔔 **Новый запрос на чат!**\n\n"
             f"От: {user.full_name}\n"
             f"Username: @{user.username if user.username else 'нет'}\n"
             f"ID: {user.id}\n\n"
             f"Чтобы начать чат, нажмите /admin"
    )

async def show_products(query, context):
    """Показывает готовые изделия"""
    
    products = [
        {
            'id': '1',
            'name': '🎄 Ёлочная игрушка',
            'price': '500 руб',
            'description': 'Красивая ёлочная игрушка из PLA пластика'
        },
        {
            'id': '2',
            'name': '🏺 Ваза',
            'price': '1200 руб',
            'description': 'Декоративная ваза для цветов'
        },
        {
            'id': '3',
            'name': '🚗 Модель машинки',
            'price': '800 руб',
            'description': 'Коллекционная модель автомобиля'
        }
    ]
    
    for product in products:
        keyboard = [[InlineKeyboardButton("✅ Купить", callback_data=f"buy_{product['id']}")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = f"{product['name']}\n\n{product['description']}\n💰 Цена: {product['price']}"
        
        await query.message.reply_text(
            text=text,
            reply_markup=reply_markup
        )

async def custom_print_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало заказа 3D печати"""
    query = update.callback_query
    user = query.from_user
    
    await query.message.reply_text(
        "📤 Пожалуйста, отправьте вашу 3D модель в формате: STL, OBJ или 3MF.\n\n"
        "После отправки файла администратор рассмотрит ваш заказ."
    )
    
    # Уведомляем админа
    await context.bot.send_message(
        chat_id=ADMIN_CHAT_ID,
        text=f"🔔 **Начало 3D печати!**\n\n"
             f"Пользователь: {user.full_name}\n"
             f"ID: {user.id}\n"
             f"Username: @{user.username if user.username else 'нет'}"
    )
    
    return WAITING_FOR_MODEL

async def handle_model_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка файла с 3D моделью"""
    user = update.effective_user
    
    if update.message.document:
        file = update.message.document
        file_name = file.file_name
        
        await update.message.reply_text(
            "✅ Спасибо! Модель получена.\n"
            "Администратор рассмотрит заказ и свяжется с вами."
        )
        
        # Уведомляем админа
        await context.bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text=f"🔔 **НОВЫЙ ФАЙЛ ДЛЯ 3D ПЕЧАТИ!**\n\n"
                 f"От: {user.full_name}\n"
                 f"ID: {user.id}\n"
                 f"Файл: {file_name}"
        )
        
        # Пересылаем файл
        await context.bot.forward_message(
            chat_id=ADMIN_CHAT_ID,
            from_chat_id=update.effective_chat.id,
            message_id=update.message.message_id
        )
    
    return ConversationHandler.END

async def process_purchase(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка покупки"""
    query = update.callback_query
    user = query.from_user
    
    products = {
        '1': 'Ёлочная игрушка',
        '2': 'Ваза',
        '3': 'Модель машинки'
    }
    
    product_id = query.data.replace('buy_', '')
    product_name = products.get(product_id, 'Неизвестный товар')
    
    await query.message.reply_text(
        f"✅ Вы выбрали: {product_name}\n\n"
        f"⏳ Администратор свяжется с вами."
    )
    
    # Уведомляем админа
    await context.bot.send_message(
        chat_id=ADMIN_CHAT_ID,
        text=f"🛒 **НОВАЯ ПОКУПКА!**\n\n"
             f"Покупатель: {user.full_name}\n"
             f"ID: {user.id}\n"
             f"Товар: {product_name}"
    )

async def support_handler(query, context):
    """Раздел поддержки"""
    
    keyboard = [
        [InlineKeyboardButton("❓ FAQ", callback_data='faq')],
        [InlineKeyboardButton("💬 Связаться с администратором", callback_data='contact_admin')],
        [InlineKeyboardButton("◀️ Назад", callback_data='back_to_main')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.message.reply_text(
        "🆘 **Раздел поддержки**\n\n"
        "Выберите действие:",
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def back_to_main(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Возврат в главное меню"""
    query = update.callback_query
    
    keyboard = [
        [InlineKeyboardButton("📦 Готовые изделия", callback_data='ready_products')],
        [InlineKeyboardButton("🖨️ 3D печать на заказ", callback_data='custom_print')],
        [InlineKeyboardButton("🆘 Поддержка", callback_data='support')],
        [InlineKeyboardButton("💬 Связаться с администратором", callback_data='contact_admin')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.message.reply_text(
        "Главное меню:",
        reply_markup=reply_markup
    )

def main():
    """Запуск бота"""
    print("🚀 ЗАПУСК БОТА С МУЛЬТИЧАТОМ...")
    print(f"👤 ID администратора: {ADMIN_CHAT_ID}")
    print("✅ Бот запущен!")
    print("\n📱 **НОВАЯ СИСТЕМА ЧАТА:**")
    print("• Можно общаться с несколькими клиентами")
    print("• Выбираете кому отвечать")
    print("• Все сообщения приходят в один чат")
    print("• Команда /admin - панель управления")
    print("• Команда /users - список пользователей\n")
    
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Обработчики
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin_panel))
    application.add_handler(CommandHandler("users", admin_panel))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_messages))
    application.add_handler(MessageHandler(filters.Document.ALL, handle_model_file))
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()