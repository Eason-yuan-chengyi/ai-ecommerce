var newbeeSwiper = new Swiper('.swiper-container', {
    speed: 750,
    autoplay: {
        delay: 4000,
        disableOnInteraction: false
    },
    loop: true,
    pagination: {
        el: '.swiper-pagination',
        clickable: true
    },
    navigation: {
        nextEl: '.swiper-button-next',
        prevEl: '.swiper-button-prev'
    }
});

$('.all-sort-list > .item').hover(function () {
    $(this).children('.item-list').css('top', '0px');
    $(this).addClass('hover');
    $(this).children('.item-list').stop(true, true).fadeIn(160);
}, function () {
    $(this).removeClass('hover');
    $(this).children('.item-list').stop(true, true).fadeOut(120);
});
