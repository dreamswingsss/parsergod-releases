function reviewCountLabel(count) {
  const tail = count % 10;
  const teens = count % 100 >= 11 && count % 100 <= 14;
  const word = teens ? 'отзывов' : tail === 1 ? 'отзыв' : tail >= 2 && tail <= 4 ? 'отзыва' : 'отзывов';
  return count + ' ' + word;
}

function reviewCountsText(rec) {
  const label = (count, place, name) => Number.isSafeInteger(count) && count >= 0
    ? reviewCountLabel(count) + ' ' + place : name + ': нет данных';
  return label(rec.reviews_2gis, 'в 2ГИС', '2ГИС') + ' · ' + label(rec.reviews_yandex, 'в Яндекс Картах', 'Яндекс Карты');
}

if (typeof module !== 'undefined') module.exports = {reviewCountLabel, reviewCountsText};
